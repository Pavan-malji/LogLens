import random,os
from datetime import datetime, timezone

from locust import HttpUser, task, between
from dotenv import load_dotenv

load_dotenv()

def make_batch(size=100):
    now = datetime.now(timezone.utc).isoformat()
    return {
        "logs": [
            {
                "timestamp": now,
                "service": "load-test",
                "level": "INFO",
                "message": f"User {random.randint(1, 9999)} did action {random.randint(1, 50)}",
            }
            for _ in range(size)
        ]
    }


class LogSender(HttpUser):
    wait_time = between(0.1, 0.5)

    @task
    def send_logs(self):
        with self.client.post(
            "/logs",
            json=make_batch(),
            headers={"X-API-Key": os.environ.get("LOGLENS_API_KEY", "")},
            catch_response=True,
        ) as resp:
            if resp.status_code != 200 and resp.status_code != 202:
                resp.failure(f"{resp.status_code}: {resp.text}")