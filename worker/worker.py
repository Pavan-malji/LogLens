import json
import sys
import time
from api.drain import Drain
from datetime import datetime

drains={}

import redis

from api import db

r = redis.Redis(host="localhost", port=6379, decode_responses=True)

STREAM = "logs_stream"
GROUP = "log_workers"
CONSUMER = sys.argv[1] if len(sys.argv) > 1 else "worker-1"

def main():
    print(f"{CONSUMER} started, waiting for batches...")
    while True:
        # block up to 5s waiting for a new message; ">" means "never delivered to anyone yet"
        resp = r.xreadgroup(GROUP, CONSUMER, {STREAM: ">"}, count=50, block=5000)
        if not resp:
            continue

        for _stream, messages in resp:
            ids = []
            rows = []
            for msg_id, fields in messages:
                pid = int(fields["project_id"])
                drain=drains.setdefault(pid,Drain())
                for d in json.loads(fields["batch"]):
                    template=drain.add(d["message"]).text()
                    rows.append((
                        pid,
                        datetime.fromisoformat(d["timestamp"]),
                        d["service"],
                        d["level"],
                        d["message"],
                        template
                    ))
                ids.append(msg_id)
            try:
                db.insert_logs(rows)
                r.xack(STREAM, GROUP, *ids)
                r.xdel(STREAM, *ids)
                print(f"{CONSUMER} stored {len(rows)} logs from {len(ids)} batches")
            except Exception as e:
                print(f"failed: {e}")
                time.sleep(1)

if __name__ == "__main__":
    main()