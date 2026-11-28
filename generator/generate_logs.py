import argparse
import json
import random
import time
from datetime import datetime,timezone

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

def run(rate,duration,spike_after):
    start = time.time()
    while time.time() - start < duration:
        elapsed = time.time() - start
        spiking = spike_after is not None and elapsed >= spike_after

        if spiking and random.random() < 0.6:
            level, template = SPIKE_TEMPLATE
        else:
            level, template = random.choice(NORMAL_TEMPLATES)

        print(json.dumps(make_log(level, template)))
        time.sleep(1 / rate)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fake log generator")
    parser.add_argument("--rate", type=float, default=10, help="logs per second")
    parser.add_argument("--duration", type=float, default=30, help="seconds to run")
    parser.add_argument("--spike-after", type=float, default=None,
                        help="seconds after which the incident starts")
    args = parser.parse_args()
    run(args.rate, args.duration, args.spike_after)