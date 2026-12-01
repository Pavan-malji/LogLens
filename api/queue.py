import json
import redis

r=redis.Redis(host="localhost",port=6379,decode_responses=True)

STREAM="logs_stream"
GROUP="log_workers"

def init_queue():
    try:
        r.xgroup_create(STREAM,GROUP,id="0",mkstream=True)
    except redis.exceptions.ResponseError as e:
        if "BUSYGROUP" not in str(e):
            raise  # group already exists is fine, anything else is a real error
def publish_batch(project_id,logs):
    payload=[
        {
            "timestamp":l.timestamp.isoformat(),
            "service":l.service,
            "level":l.level,
            "message":l.message,
        }
        for l in logs
    ]
    r.xadd(STREAM,{"project_id":str(project_id),"batch":json.dumps(payload)})