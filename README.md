# LogLens

A self-hosted incident detection platform for application logs. Think of it as a smoke detector for software: it ingests logs from many apps, groups similar ones into templates, detects abnormal spikes automatically, and exposes incidents through an API.

> Status: in progress. Ingestion, auth, multi-tenancy, rate limiting, template mining and z-score incident detection are done. Isolation Forest, dashboard and similar-incident search are next.

## Architecture

```
Generator -> API (FastAPI) -> Redis Streams -> Worker (Drain) -> Postgres
                                                                    |
                              Detector (every 60 s, z-score) -> incidents table -> GET /incidents
```

- **API**: authenticates each request with an API key, validates logs with Pydantic, applies a per-project rate limit, pushes batches to Redis tagged with the project id, and replies `202` immediately.
- **Queue**: Redis Streams with a consumer group. Messages are acked and deleted only after a successful DB write (at-least-once delivery).
- **Worker**: reads up to 50 batches at a time, assigns each log a template using a per-project Drain instance, bulk-writes to Postgres with `COPY`, then acks.
- **Detector**: a separate process that runs every 60 seconds. For each project it counts logs per template per minute and compares the last complete minute against a rolling 10-minute history using a z-score. Findings are saved to `incidents`.
- **Database**: Postgres 16 with `projects`, `logs` and `incidents` tables.

## ML / analysis

- **Template mining (simplified Drain)**: logs are preprocessed (IPs and numbers become `<*>`), bucketed by word count, and merged into templates when word-level similarity is at least 0.7. Positions that differ become `<*>`. One Drain instance per project, so tenants never share templates.
- **Anomaly detection (z-score)**: `z = (count - mean) / std` per template per minute. Safeguards:
  - standard deviation floored at 1.0 to avoid division by zero
  - minimum count of 20 to ignore spikes on tiny counts
  - only judges complete minutes
  - only learns from minutes where the project was active, and waits for at least 5 minutes of history (cold start)
  - excludes minutes already flagged as incidents from the baseline, so a long outage cannot teach the detector it is normal

## Security

- **API keys**: random (`secrets.token_urlsafe`), shown once at creation.
- **Hashed storage**: only the SHA-256 hash is stored, so a database leak does not expose usable keys.
- **Authentication**: `X-API-Key` header checked by a FastAPI dependency; missing or invalid key returns `401`.
- **Multi-tenancy**: `project_id` is derived from the authenticated key, never from client input. It travels through the queue and is stored on every log. `GET /logs` and `GET /incidents` filter by it.
- **Rate limiting**: per-project fixed-window counter in Redis (`INCR` + `EXPIRE`), 600 requests/minute, returns `429` with `Retry-After`.
- **Input limits**: max 1000 logs per batch, 5000 characters per message, `limit` on `GET /incidents` capped at 200.
- **Secrets**: kept in `.env` (gitignored); `.env.example` lists variable names.

## API

| Method | Path | Description |
|---|---|---|
| POST | `/logs` | Ingest a batch of logs (returns 202) |
| GET | `/logs` | Count and latest logs for the caller's project |
| GET | `/incidents` | Detected incidents for the caller's project, newest first |
| GET | `/health` | Liveness check |

All except `/health` require the `X-API-Key` header.

## Tech stack

Python, FastAPI, Pydantic, Redis Streams, PostgreSQL, psycopg (connection pool), Docker Compose, Locust.

## Run locally

```bash
docker compose up -d                  # Postgres + Redis
python -m venv venv
venv\Scripts\activate                 # Windows (Mac/Linux: source venv/bin/activate)
pip install fastapi "uvicorn[standard]" "psycopg[binary,pool]" redis requests locust python-dotenv

uvicorn api.main:app --reload         # terminal 1: API (start first, creates tables and queue group)
python -m worker.worker               # terminal 2: worker
python -m detector.run                # terminal 3: detector
```

Create a project and copy the key it prints (shown only once):

```bash
python -m scripts.create_project my-app
```

Put the key in `.env`:

```
LOGLENS_API_KEY=ll_your_key_here
```

Send 10 minutes of fake logs with an incident after 7 minutes:

```bash
python generator/generate_logs.py --rate 5 --duration 600 --spike-after 420 --send
```

About 1 to 2 minutes after the incident starts, the detector prints an `INCIDENT` line. Read results with `GET /incidents` at `http://127.0.0.1:8000/docs`.

## Load testing

```bash
locust -f loadtest/locustfile.py --host http://127.0.0.1:8000
```

Setup: 50 users, 100 logs per request, everything on one laptop (API, worker, Redis, Postgres, Locust share the CPU). Rate limit raised for the test.

| Metric | Before | After queue/COPY fix | With auth + rate limit |
|---|---|---|---|
| RPS | ~114 | ~128 | ~108 |
| Median latency | 71 ms | 67 ms | 120 ms |
| p95 latency | 200 ms | 160 ms | 320 ms |
| Failures | 0 | 0 | 0 |
| Peak queue backlog | 9,500 batches | ~25 | 72 |

**Finding:** the API accepted logs ~5x faster than the worker stored them. The bottleneck was the DB write path (row-by-row INSERTs, one transaction/ack/delete per message).
**Fix:** bulk `COPY` plus reading up to 50 messages per transaction. Backlog dropped from 9,500 to ~25.
**Security cost:** auth (one Postgres lookup) and rate limiting (one Redis INCR) roughly doubled latency and cut throughput ~15%. 8,192 requests x 100 logs produced 819,400 stored rows (at-least-once delivery, no loss).
**Limits:** short runs on one laptop; the runs differ in length, so the comparison is approximate.

## Design decisions

- **Queue between API and DB**: absorbs spikes and keeps the API available if Postgres is slow.
- **Ack after insert**: a crashed worker leaves the message pending instead of losing it.
- **SHA-256 for API keys** (not bcrypt): keys are long and random, so slow hashing adds cost without safety.
- **Template mining in the worker, detection in a separate process**: analysis never slows ingestion.
- **Identity from the key, not the request**: the server decides which project a request belongs to.

## Known limits

- Redis persistence is not enabled; a Redis crash loses queued batches.
- If the stream or consumer group is deleted while the worker runs, the worker crashes and must be restarted.
- Drain state lives in worker memory and is relearned after a restart; early rows may carry a more specific template. Multiple workers would each keep their own state.
- The Drain threshold (0.7) is a trade-off; lower values over-merge unrelated lines.
- The detector needs 5 active minutes of history, looks at one template at a time, and does not model daily traffic patterns.
- Detection latency is about 1 to 2 minutes (one-minute aggregation plus the 60 s loop).
- Rate limiting is fixed-window (up to 2x burst at boundaries), counts requests not logs, and reads and writes share one counter.
- Every authenticated request does one Postgres lookup (no caching yet).

## Roadmap

- [x] Ingestion API with validation
- [x] Redis queue and worker, load testing and optimization
- [x] API key auth, multi-tenant isolation, rate limiting
- [x] Template mining (Drain)
- [x] Z-score anomaly detection with incidents table and `GET /incidents`
- [ ] Isolation Forest detector (scikit-learn) and comparison with z-score
- [ ] Cache API key lookups
- [ ] Dashboard
- [ ] Embeddings and similar-incident search, LLM explanation
- [ ] Prometheus/Grafana monitoring, CI/CD, deployment