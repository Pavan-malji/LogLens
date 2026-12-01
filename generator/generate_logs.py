import argparse
import os
import json
import requests
import random
import time
from datetime import datetime,timezone
from dotenv import load_dotenv

load_dotenv()
API_URL="http://127.0.0.1:8000/logs"
SERVICES=["auth-service","payment-service","order-service","server-services"]
# (level, message template). {placeholders} get filled with random values.
NORMAL_TEMPLATES = [
    ("INFO", "User {user_id} logged in from {ip}"),
    ("INFO", "Order {order_id} created for user {user_id}"),
    ("INFO", "Payment {order_id} completed in {ms}ms"),
    ("WARN", "Slow response from database: {ms}ms"),
    ("ERROR", "User {user_id} failed login from {ip}"),
]

# This is the "incident": appears rarely at first, then floods in.
SPIKE_TEMPLATE = ("ERROR", "Payment gateway timeout for order {order_id} after {ms}ms")

def random_ip():
    return ".".join(str(random.randint(1,255)) for _ in range(4))

def make_log(level,template):
    message=template.format(
        user_id=random.randint(1,9999),
        order_id=random.randint(10000, 99999),
        ip=random_ip(),
        ms=random.randint(50, 5000),
    )
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": random.choice(SERVICES),
        "level": level,
        "message": message,
    }
def send_batch(batch):
    headers={"X-API-Key":os.environ.get("LOGLENS_API_KEY","")}
    try:
        response=requests.post(API_URL,json={"logs":batch},headers=headers,timeout=5)
        print(f"sent {len(batch)} logs -> status {response.status_code}")
    except requests.exceptions.RequestException as e:
        print(f"failed to send: {e}")

def run(rate, duration, spike_after, send):
    start = time.time()
    batch = []
    last_sent = time.time()

    while time.time() - start < duration:
        elapsed = time.time() - start
        spiking = spike_after is not None and elapsed >= spike_after

        if spiking and random.random() < 0.6:
            level, template = SPIKE_TEMPLATE
        else:
            level, template = random.choice(NORMAL_TEMPLATES)

        log = make_log(level, template)

        if send:
            batch.append(log)
            # send once per second, or earlier if batch gets big
            if time.time() - last_sent >= 1 or len(batch) >= 500:
                send_batch(batch)
                batch = []
                last_sent = time.time()
        else:
            print(json.dumps(log))

        time.sleep(1 / rate)

    if send and batch:
        send_batch(batch)  # send whatever is left at the end

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fake log generator")
    parser.add_argument("--rate", type=float, default=10, help="logs per second")
    parser.add_argument("--duration", type=float, default=30, help="seconds to run")
    parser.add_argument("--spike-after", type=float, default=None,
                        help="seconds after which the incident starts")
    parser.add_argument("--send", action="store_true",
                        help="send logs to the API instead of printing")
    args = parser.parse_args()
    run(args.rate, args.duration, args.spike_after, args.send)