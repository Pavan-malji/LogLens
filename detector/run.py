import time
from datetime import datetime, timedelta,timezone
from api import db,detector,ml_detector

HISTORY=10

def run_once():
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    target = now - timedelta(minutes=1)                       # last complete minute
    history = [target - timedelta(minutes=i) for i in range(1, HISTORY + 1)]
    for pid in db.list_project_ids():
        for template, count, mean, z in detector.detect(pid, target, history):
            db.save_incident(pid, target, template, count, mean, z)
            print(f"INCIDENT project={pid} {target:%H:%M} {template} count={count} mean={mean} z={z}")
    for pid in db.list_project_ids():
        result = ml_detector.detect_ml(pid)
        if result:
            minute, score, changes = result
            db.save_ml_incident(pid, minute, score, changes)
            print(f"ML INCIDENT project={pid} {minute:%H:%M} score={score:.2f} top={changes[0]['template']}")


def main():
    print("detector started")
    while True:
        run_once()
        time.sleep(60)


if __name__ == "__main__":
    main()
