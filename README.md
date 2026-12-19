# LogLens

A self-hosted incident detection platform for application logs. It ingests logs from many apps, groups similar lines into templates, detects abnormal behavior with two complementary detectors, explains combined anomalies in plain English with an LLM, and shows everything on a small dashboard.

> Status: core pipeline, security, detection, LLM explanation and dashboard are done. Monitoring, CI/CD and deployment are next.

## Architecture

```
Generator -> API (FastAPI) -> Redis Streams -> Worker (Drain) -> Postgres
                                                                    |
                   Detector process (every 60 s) <------------------+
                     |- z-score per template      -> incidents
                     |- Isolation Forest          -> ml_incidents -> LLM summary
API: GET /incidents, GET /ml-incidents, GET /dashboard
```

- **API**: authenticates with an API key, validates logs (Pydantic), rate-limits per project, pushes batches to Redis tagged with the project id, replies `202`.
- **Queue**: Redis Streams with a consumer group. Messages are acked and deleted only after a successful DB write (at-least-once delivery).
- **Worker**: reads up to 50 batches, assigns each log a template using a per-project Drain instance, bulk-writes with `COPY`, then acks.
- **Detector**: separate process, runs every 60 s, applies both detectors to every project.
- **Database**: Postgres 16 with `projects`, `logs`, `incidents` and `ml_incidents`.
- **Dashboard**: one static HTML page, no build step.

## ML and analysis

- **Template mining (simplified Drain)**: numbers and IPs become `<*>`, lines are bucketed by word count and merged into templates at 0.7 word-level similarity; differing positions become `<*>`. One instance per project.
- **Detector 1, z-score**: per template per minute, `z = (count - mean) / std` against a rolling 10-minute history. Safeguards: std floored at 1.0, minimum count 20, only complete minutes, only active minutes count as history, at least 5 minutes of history (cold start), and minutes already flagged are excluded from the baseline so a long outage cannot become "normal".
- **Detector 2, Isolation Forest (scikit-learn)**: one row per minute, one column per template, trained on the previous 240 minutes, scoring the newest complete minute. It needs at least 60 minutes of data. For each flagged minute it reports the three templates deviating most (per-template z-scores).
- **LLM explanation**: the top deviating templates are sent to a Gemini model, which writes a short plain-English summary stored with the incident. The LLM only explains and never detects, runs once per new incident, and is capped per day. If the call fails, the incident is saved without a summary. All LLM code is in `api/explainer.py`, and the model is configured in `.env`.

### Detector comparison (synthetic 3-hour dataset with planted incidents)

| Planted incident | Z-score | Isolation Forest |
|---|---|---|
| Single-template spike (timeout flood) | caught (z=179) | caught in batch evaluation; missed in the online test |
| Subtle combined shift (5 min, 4 templates move together) | 1 of 5 minutes, via one template | 3 of 5 minutes (batch); caught in the online test with a readable explanation |
| Failed-login burst (3 min) | caught (z=15.6) | 2 of 3 minutes (batch); missed in the online test |
| False alarms in ~160 normal minutes | 5 | 2 |

Conclusion: z-score is simple, explainable and best for lone spikes. Isolation Forest sees combinations but cannot say which template is responsible on its own, so the per-template deviation list supplies that. They are complementary, and LogLens runs both. The Isolation Forest results depend on the `contamination` setting, so they are partly tuned to this dataset.

## Security

- **API keys**: random (`secrets.token_urlsafe`), shown once. Only the SHA-256 hash is stored.
- **Authentication**: `X-API-Key` header via a FastAPI dependency; missing or invalid key returns `401`.
- **Multi-tenancy**: `project_id` comes from the authenticated key, never from client input, and filters every read (`/logs`, `/incidents`, `/ml-incidents`).
- **Rate limiting**: per-project fixed-window counter in Redis (`INCR` + `EXPIRE`), 600 requests/minute, `429` with `Retry-After`.
- **Input limits**: max 1000 logs per batch, 5000 characters per message, `limit` capped at 200.
- **XSS-safe dashboard**: all API data is rendered with `textContent`, never `innerHTML`.
- **Secrets**: in `.env` (gitignored), including the LLM key.

## API

| Method | Path | Description |
|---|---|---|
| POST | `/logs` | Ingest a batch (returns 202) |
| GET | `/logs` | Count and latest logs for the caller's project |
| GET | `/incidents` | Z-score incidents, newest first |
| GET | `/ml-incidents` | Isolation Forest incidents with top changes and summary |
| GET | `/dashboard` | Dashboard page (data calls still need a key) |
| GET | `/health` | Liveness check |

## Run locally

```bash
docker compose up -d                  # Postgres + Redis
python -m venv venv
venv\Scripts\activate                 # Windows (Mac/Linux: source venv/bin/activate)
pip install fastapi "uvicorn[standard]" "psycopg[binary,pool]" redis requests locust python-dotenv scikit-learn pandas

uvicorn api.main:app --reload         # terminal 1 (start first: creates tables and the queue group)
python -m worker.worker               # terminal 2
python -m detector.run                # terminal 3
```

Create a project (the key is shown once) and put it in `.env`:

```bash
python -m scripts.create_project my-app
```

```
LOGLENS_API_KEY=ll_your_key_here
GEMINI_API_KEY=your_gemini_key
GEMINI_MODEL=your-model-name
```

Send 10 minutes of fake logs with an incident after 7 minutes, then open `http://127.0.0.1:8000/dashboard`:

```bash
python generator/generate_logs.py --rate 5 --duration 600 --spike-after 420 --send
```

To test the ML detector without waiting hours, generate 3 hours of history with planted incidents under a separate project:

```bash
python -m scripts.create_project history-demo
python -m scripts.make_history
python -m scripts.zscore_eval         # z-score results
python -m scripts.iforest_eval        # Isolation Forest results
python -m scripts.ml_demo             # online detector + LLM summary
```

## Load testing

`locust -f loadtest/locustfile.py --host http://127.0.0.1:8000` (50 users, 100 logs per request, everything on one laptop, rate limit raised for the test).

| Metric | Initial | After queue/COPY fix | With auth + rate limit |
|---|---|---|---|
| RPS | ~114 | ~128 | ~108 |
| Median latency | 71 ms | 67 ms | 120 ms |
| p95 latency | 200 ms | 160 ms | 320 ms |
| Failures | 0 | 0 | 0 |
| Peak queue backlog | 9,500 batches | ~25 | 72 |

**Finding:** the API accepted logs about 5x faster than the worker stored them; the bottleneck was row-by-row INSERTs and one transaction/ack/delete per message. **Fix:** bulk `COPY` and up to 50 messages per transaction. **Security cost:** auth (one Postgres lookup) and rate limiting (one Redis INCR) roughly doubled latency and cut throughput about 15%. 8,192 requests x 100 logs produced 819,400 stored rows (no loss; at-least-once delivery). Runs were short and on one laptop, so treat the comparison as approximate.

## Design decisions

- **Queue between API and DB**: absorbs spikes and keeps the API available if Postgres is slow.
- **Ack after insert**: a crash leaves the message pending instead of losing it.
- **Template mining in the worker, detection in its own process**: analysis never slows ingestion.
- **SHA-256 for API keys** (not bcrypt): keys are long and random.
- **Two detectors, one explainer**: z-score for clear spikes, Isolation Forest for combined shifts, LLM only to explain.
- **LLM isolated in one module**: the provider can be swapped by editing `api/explainer.py`.

## Known limits

- Redis persistence is off; a Redis crash loses queued batches.
- If the stream or consumer group is deleted while the worker runs, the worker crashes and must be restarted.
- Drain state lives in worker memory and is relearned after a restart; multiple workers would each keep their own.
- Detection latency is about 1 to 2 minutes (one-minute buckets plus a 60 s loop).
- The z-score detector needs 5 active minutes of history and does not model daily traffic patterns.
- Isolation Forest needs 60 minutes of data, is sensitive to `contamination`, and retrains on every run.
- LLM summaries are best-effort: if the provider is busy or the daily cap is reached, the incident is saved without one, and it is not retried.
- Rate limiting is fixed-window (up to 2x burst at boundaries), counts requests not logs, and reads and writes share one counter.
- Every authenticated request does one Postgres lookup (no caching yet).
- There is no key rotation or user login; projects are created by an admin script.

## Roadmap

- [x] Ingestion API, Redis queue, worker, load testing and optimization
- [x] API key auth, multi-tenant isolation, rate limiting
- [x] Template mining (Drain)
- [x] Z-score and Isolation Forest detectors, comparison on synthetic data
- [x] LLM explanation, `GET /incidents`, `GET /ml-incidents`, dashboard
- [ ] Retry and backfill for LLM summaries
- [ ] Cache API key lookups; key rotation
- [ ] Prometheus/Grafana monitoring
- [ ] Containerize everything, CI/CD (GitHub Actions), deploy