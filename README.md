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
| API throughput | ~114 req/s (~11,400 logs/s) | |
| Median latency | 71 ms | |
| p95 latency | 200 ms | |
| Failures | 0 | |
| Worker throughput | ~2,000 logs/s | |
| Peak queue backlog | 9,500 batches | |

**Finding:** the API accepted logs ~5x faster than the worker stored them, so the queue backlog grew. The bottleneck was the DB write path (row-by-row INSERTs, one transaction per message).

**Fix:** bulk `COPY` into Postgres, and processing/acking multiple messages per transaction.

## Design decisions

- **Queue between API and DB**: absorbs traffic spikes and keeps the API available if Postgres is slow or down.
- **Ack after insert**: a crashed worker leaves the message pending instead of losing it.
- **Delete after ack**: keeps Redis memory bounded; Postgres is the permanent store.
- **Known limit**: Redis has no persistence enabled yet, so a Redis crash loses queued batches.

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