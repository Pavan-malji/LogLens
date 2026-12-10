# LogLens

A self-hosted incident detection platform for application logs. Think of it as a smoke detector for software: it ingests logs from many apps, groups similar ones, detects abnormal spikes, and (eventually) explains likely causes.

> Status: in progress. Ingestion pipeline, load testing, API key auth and multi-tenant isolation are done. Rate limiting and ML analysis are next.

## Architecture

```
Fake app (generator) -> API (FastAPI) -> Queue (Redis Streams) -> Worker -> Postgres
```

- **API**: authenticates each request with an API key, validates logs with Pydantic, pushes batches to Redis tagged with the project id, and replies `202` immediately.
- **Queue**: Redis Streams with a consumer group. Messages are acked and deleted only after a successful DB write (at-least-once delivery).
- **Worker**: reads up to 50 batches at a time, bulk-writes them to Postgres with `COPY`, then acks. Multiple workers can run in parallel.
- **Database**: Postgres 16 with `projects` and `logs` tables. Indexes on `logs (timestamp)` and `logs (project_id, timestamp)`.

## Security

- **API keys**: each project gets a random key (`secrets.token_urlsafe`), shown once at creation.
- **Hashed storage**: only the SHA-256 hash of a key is stored, so a database leak does not expose usable keys.
- **Authentication**: `X-API-Key` header checked by a FastAPI dependency. Missing or invalid key returns `401`.
- **Multi-tenancy**: `project_id` is derived from the authenticated key (never from client input), travels through the queue, and is stored on every log. `GET /logs` filters by it, so one project cannot read another's data.
- **Input limits**: max 1000 logs per batch and 5000 characters per message.
- **Secrets**: kept in `.env` (gitignored); `.env.example` shows the variable names.

## Tech stack

Python, FastAPI, Pydantic, Redis Streams, PostgreSQL, psycopg (connection pool), Docker Compose, Locust.

## Run locally

```bash
docker compose up -d                  # Postgres + Redis
python -m venv venv
venv\Scripts\activate                 # Windows (Mac/Linux: source venv/bin/activate)
pip install fastapi "uvicorn[standard]" "psycopg[binary,pool]" redis requests locust python-dotenv

uvicorn api.main:app --reload         # terminal 1: API (start first, it creates tables and the queue group)
python -m worker.worker               # terminal 2: worker
```

Create a project and copy the key it prints (shown only once):

```bash
python -m scripts.create_project my-app
```

Put the key in a `.env` file in the project root:

```
LOGLENS_API_KEY=ll_your_key_here
```

Send fake logs (including a simulated incident after 5 seconds):

```bash
python generator/generate_logs.py --rate 20 --duration 10 --spike-after 5 --send
```

Read your project's logs (send the key in the `X-API-Key` header), or use `http://127.0.0.1:8000/docs`:

```
GET /logs
```

## Load testing

```bash
locust -f loadtest/locustfile.py --host http://127.0.0.1:8000
```

Setup: 50 users, spawn rate 5, 100 logs per request, everything on one laptop (API, worker, Redis, Postgres, Locust share the CPU). These results were measured **before** API key auth was added.

| Metric | Before | After |
|---|---|---|
| API throughput | ~114 req/s (~11,400 logs/s) | ~128 req/s (~12,850 logs/s) |
| Median latency | 71 ms | 67 ms |
| p95 latency | 200 ms | 160 ms |
| Failures | 0 | 0 |
| Worker throughput | ~2,000 logs/s | keeps pace with API (~12,850 logs/s) |
| Peak queue backlog | 9,500 batches | ~25 batches |
| Drain time after test | ~6+ minutes | near instant |


### Load test with auth + rate limiting (1 min, 50 users)

| Metric | Before auth | With auth + rate limit |
|---|---|---|
| RPS | ~128 | ~108 |
| Median latency | 67 ms | 120 ms |
| p95 latency | 160 ms | 320 ms |
| Failures | 0 | 0 |
| Peak queue backlog | ~25 | 72 |

Auth (one Postgres lookup per request) and rate limiting (one Redis INCR) roughly doubled latency and cut throughput ~15%. Verified 819,400 rows stored for 8,192 requests x 100 logs (at-least-once delivery, no loss). The runs differ in length (20 s vs 1 min), so treat the comparison as approximate.

**Finding:** the API accepted logs ~5x faster than the worker stored them, so the queue backlog grew to 9,500 batches. The bottleneck was the DB write path: row-by-row INSERTs and one transaction, one ack and one delete per message.

**Fix:** bulk `COPY` into Postgres, plus reading up to 50 messages at a time and storing and acking them in a single transaction. Messages are still acked only after a successful insert.

**Result:** peak backlog dropped from 9,500 to ~25 batches and the queue drained in real time. The small RPS and latency gains are likely side effects of the worker no longer competing with the API for CPU and Postgres.

**Correctness check:** 2,499 requests x 100 logs = 249,900 expected; Postgres held 250,700 rows (the extra rows are likely leftovers from earlier runs or in-flight requests). No logs were lost.

**Limits of this test:** a short run (~20 s) on one laptop. Locust with 50 users and 0.1-0.5 s wait caps near ~166 req/s, so the worker's true ceiling is not yet measured. Auth adds one Postgres lookup per request; its cost has not been measured yet.

## Design decisions

- **Queue between API and DB**: absorbs traffic spikes and keeps the API available if Postgres is slow or down.
- **Ack after insert**: a crashed worker leaves the message pending instead of losing it.
- **Delete after ack**: keeps Redis memory bounded; Postgres is the permanent store.
- **SHA-256 for API keys** (not bcrypt): keys are long and random, so slow hashing adds cost without adding safety.
- **Identity from the key, not the request**: the server decides which project a request belongs to.
- **Rate limiting**: per-project fixed-window counter in Redis (`INCR` + `EXPIRE`), 600 requests/minute. Returns `429` with a `Retry-After` header. It counts requests, not logs.
## Known limits

- Redis persistence is not enabled, so a Redis crash loses queued batches.
- If the Redis stream or consumer group is deleted while the worker runs, the worker crashes and must be restarted after the API recreates the group.
- Every authenticated request does one Postgres lookup (no caching yet).
- Fixed-window limiting allows up to 2x bursts at window boundaries, and reads and writes share one counter.
-Drain state is in worker memory, so it is relearned after a restart; early rows may carry a more specific template

## Roadmap

- [x] Stage 0: log generator
- [x] Stage 1: ingestion API with validation
- [x] Stage 2: Redis queue and worker
- [x] Stage 3: load testing and first optimization
- [x] Stage 4: API key auth (hashed keys) and multi-tenant isolation
- [x] Rate limiting per project (Redis)
- [x] Re-run load test with auth, consider caching key lookups
- [ ] Log template mining (Drain)
- [ ] Anomaly detection (z-score, Isolation Forest)
- [ ] Dashboard
- [ ] Embeddings and similar-incident search
- [ ] Prometheus/Grafana monitoring, CI/CD, deployment
