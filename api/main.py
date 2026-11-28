from fastapi import FastAPI
from api.schemas import LogBatch

app=FastAPI(title="LogLens API")
received_logs=[]
@app.get("/health")
def health():
    return {"status":"ok"}

@app.post("/logs",status_code=202)
def ingest_logs(batch:LogBatch):
    received_logs.extend(batch.logs)
    return {"accepted":len(batch.logs),"total_in_memory":len(received_logs)} 
print(received_logs)