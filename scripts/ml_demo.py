from datetime import timedelta

from api import db, ml_detector

with db.pool.connection() as conn:
    pid = conn.execute("SELECT id FROM projects WHERE name='history-demo'").fetchone()[0]
    first = conn.execute(
        "SELECT MIN(date_trunc('minute', timestamp)) FROM logs WHERE project_id=%s", (pid,)
    ).fetchone()[0]

for m in (100, 131, 161, 50):      # 3 planted incidents + 1 normal minute
    until = first + timedelta(minutes=m + 1)   # target = minute m
    print(m, ml_detector.detect_ml(pid, until))