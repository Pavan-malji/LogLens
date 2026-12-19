import random
from datetime import datetime, timedelta, timezone

from api import db

MINUTES = 180

BASE = {  # template -> (normal mean per minute, template text)
    "orders":  (55, "Order <*> created for user <*>"),
    "payment": (60, "Payment <*> completed in <*>ms"),
    "login":   (62, "User <*> logged in from <*>"),
    "failed":  (50, "User <*> failed login from <*>"),
    "slow":    (55, "Slow response from database: <*>ms"),
    "timeout": (0,  "Payment gateway timeout for order <*> after <*>ms"),
}
LEVEL = {"orders": "INFO", "payment": "INFO", "login": "INFO",
         "failed": "ERROR", "slow": "WARN", "timeout": "ERROR"}


def rate(name, minute):
    mean = BASE[name][0]
    if minute == 100 and name == "timeout":
        return 150                                   # timeout flood
    if 130 <= minute < 135:                          # subtle combined shift
        if name in ("orders", "payment", "login"):
            return mean * 0.6
        if name == "slow":
            return mean * 1.5
    if 160 <= minute < 163 and name == "failed":     # failed login burst
        return mean * 3
    return mean


def main():
    with db.pool.connection() as conn:
        pid = conn.execute(
            "SELECT id FROM projects WHERE name = 'history-demo'"
        ).fetchone()[0]
        conn.execute("DELETE FROM logs WHERE project_id = %s", (pid,))
        start = datetime.now(timezone.utc).replace(second=0, microsecond=0) \
            - timedelta(minutes=MINUTES)

        with conn.cursor() as cur:
            with cur.copy(
                "COPY logs (project_id, timestamp, service, level, message, template) FROM STDIN"
            ) as copy:
                for m in range(MINUTES):
                    for name, (_, text) in BASE.items():
                        n = max(0, int(random.gauss(rate(name, m), (rate(name, m) ** 0.5))))
                        for _ in range(n):
                            ts = start + timedelta(minutes=m, seconds=random.uniform(0, 59.9))
                            copy.write_row((pid, ts, "demo", LEVEL[name], text, text))
    print(f"history-demo (project {pid}): wrote {MINUTES} minutes")


if __name__ == "__main__":
    main()