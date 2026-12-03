from fastapi import Depends,FastAPI
from api import db,queue
from api.schemas import LogBatch
from api.auth import require_project

app=FastAPI(title="LogLens API")

@app.on_event("startup")
def startup():
    db.init_db()
    queue.init_queue()

@app.get("/health")
def health():
    return {"status":"ok"}

@app.post("/logs",status_code=202)
def ingest_logs(batch:LogBatch,project=Depends(require_project)):
    # db.insert_logs(batch.logs)
    queue.publish_batch(project["id"],batch.logs)
    return {"accepted":len(batch.logs),"project":project["name"]}
@app.get("/logs")
def list_logs(project=Depends(require_project)):
    pid=project["id"]
    return {
        "project": project["name"],
        "count": db.count_logs(pid),
        "latest": db.latest_logs(pid, 5),
    }