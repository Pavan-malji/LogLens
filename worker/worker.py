import json
import sys
import time
from datetime import datetime

import redis

from api import db

r = redis.Redis(host="localhost", port=6379, decode_responses=True)

STREAM = "logs_stream"
GROUP = "log_workers"
CONSUMER = sys.argv[1] if len(sys.argv) > 1 else "worker-1"


class Row:
    """Small stand-in so db.insert_logs can read .timestamp, .service, etc."""
    def __init__(self, d):
        self.timestamp = datetime.fromisoformat(d["timestamp"])
        self.service = d["service"]
        self.level = d["level"]
        self.message = d["message"]


def main():
    print(f"{CONSUMER} started, waiting for batches...")
    while True:
        # block up to 5s waiting for a new message; ">" means "never delivered to anyone yet"
        resp = r.xreadgroup(GROUP, CONSUMER, {STREAM: ">"}, count=10, block=5000)
        if not resp:
            continue

        for _stream, messages in resp:
            for msg_id, fields in messages:
                try:
                    logs = [Row(d) for d in json.loads(fields["batch"])]
                    db.insert_logs(logs)
                    r.xack(STREAM, GROUP, msg_id)   # only acknowledge AFTER the DB write succeeds
                    r.xdel(STREAM,msg_id)
                    print(f"{CONSUMER} stored {len(logs)} logs")
                except Exception as e:
                    print(f"failed on {msg_id}: {e}")  # not acked, so it stays pending for retry
                    time.sleep(1)


if __name__ == "__main__":
    main()