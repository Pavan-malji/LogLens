# LogLens

A self-hosted incident detection platform for application logs. Think of it as a smoke detector for software: it ingests logs from many apps, groups similar ones, detects abnormal spikes, and (eventually) explains likely causes.

> Status: in progress. Stages 0-3 complete (ingestion pipeline + load testing). ML analysis is next.

## Architecture

```
Fake app (generator) -> API (FastAPI) -> Queue (Redis Streams) -> Worker -> Postgres
```

- **API**: validates logs with Pydantic, pushes batches to Redis, replies `202` immediately.
- **Queue**: Redis Streams with a consumer group. Messages are acked and deleted only after a successful DB write (at-least-once delivery).
- **Worker**: reads batches, writes to Postgres, acks. Multiple workers can run in parallel.
- **Database**: Postgres 16, `logs` table indexed on `timestamp`.

## Tech stack

Python, FastAPI, Pydantic, Redis Streams, PostgreSQL, psycopg (connection pool), Docker Compose, Locust.

## Run locally

```bash
docker compose up -d                  # Postgres + Redis
python -m venv venv
venv\Scripts\activate                 # Windows (Mac/Linux: source venv/bin/activate)
pip install fastapi "uvicorn[standard]" "psycopg[binary,pool]" redis requests locust

uvicorn api.main:app --reload         # terminal 1: API
python -m worker.worker               # terminal 2: worker
python generator/generate_logs.py --rate 20 --duration 10 --spike-after 5 --send   # terminal 3
```

Check stored logs at `http://127.0.0.1:8000/logs`.

## Load testing

```bash
locust -f loadtest/locustfile.py --host http://127.0.0.1:8000
```

Setup: 50 users, spawn rate 5, 100 logs per request, everything on one laptop (API, worker, Redis, Postgres, Locust share the CPU).

| Metric | Before | After |
|---|---|---|
| API throughput | ~114 req/s (~11,400 logs/s) | ~128 req/s (~12,850 logs/s) |
| Median latency | 71 ms | 67 ms |
| p95 latency | 200 ms | 160 ms |
| Failures | 0 | 0 |
| Worker throughput | ~2,000 logs/s | keeps pace with API (~12,850 logs/s) |
| Peak queue backlog | 9,500 batches | ~25 batches |
| Drain time after test | ~6+ minutes | near instant |

**Finding:** the API accepted logs ~5x faster than the worker stored them, so the queue backlog grew to 9,500 batches. The bottleneck was the DB write path: row-by-row INSERTs and one transaction, one ack and one delete per message.

**Fix:** bulk `COPY` into Postgres, plus reading up to 50 messages at a time and storing and acking them in a single transaction. Messages are still acked only after a successful insert.

**Result:** peak backlog dropped from 9,500 to ~25 batches and the queue drained in real time. The small RPS and latency gains are likely side effects of the worker no longer competing with the API for CPU and Postgres.

**Correctness check:** 2,499 requests x 100 logs = 249,900 expected; Postgres held 250,700 rows (the extra 800 are likely leftovers from earlier runs or in-flight requests). No logs were lost.

**Limits of this test:** a short run (~20 s) on one laptop, with the API, worker, Redis, Postgres and Locust sharing the CPU. Locust with 50 users and 0.1-0.5 s wait caps near ~166 req/s, so the worker's true ceiling is not yet measured.

## Design decisions

- **Queue between API and DB**: absorbs traffic spikes and keeps the API available if Postgres is slow or down.
- **Ack after insert**: a crashed worker leaves the message pending instead of losing it.
- **Delete after ack**: keeps Redis memory bounded; Postgres is the permanent store.
- **Known limit-1**: Redis has no persistence enabled yet, so a Redis crash loses queued batches.
- **Known limit-2**: if the Redis stream or consumer group is deleted while the worker runs, the worker crashes and must be restarted after the API recreates the group.

## Roadmap

- [x] Stage 0: log generator
- [x] Stage 1: ingestion API with validation
- [x] Stage 2: Redis queue and worker
- [x] Stage 3: load testing and first optimization
- [ ] API key auth and rate limiting
- [ ] Log template mining (Drain)
- [ ] Anomaly detection (z-score, Isolation Forest)
- [ ] Dashboard
- [ ] Embeddings and similar-incident search
- [ ] Prometheus/Grafana monitoring, CI/CD, deployment