from fastapi import FastAPI
from api import db,queue
from api.schemas import LogBatch

app=FastAPI(title="LogLens API")

@app.on_event("startup")
def startup():
    db.init_db()
    queue.init_queue()

@app.get("/health")
def health():
    return {"status":"ok"}

@app.post("/logs",status_code=202)
def ingest_logs(batch:LogBatch):
    # db.insert_logs(batch.logs)
    queue.publish_batch(batch.logs)
    return {"accepted":len(batch.logs)}
@app.get("/logs")
def list_logs():
    return {"count": db.count_logs(), "latest": db.latest_logs(5)}