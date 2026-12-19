from datetime import timedelta

from api import db, detector

with db.pool.connection() as conn:
    pid = conn.execute("SELECT id FROM projects WHERE name='history-demo'").fetchone()[0]
    first = conn.execute(
        "SELECT MIN(date_trunc('minute', timestamp)) FROM logs WHERE project_id=%s", (pid,)
    ).fetchone()[0]

for m in range(20, 179):
    target = first + timedelta(minutes=m)
    history = [target - timedelta(minutes=i) for i in range(1, 11)]
    found = detector.detect(pid, target, history)
    if found:
        print(f"minute {m}:", [(t[:25], c, z) for t, c, _, z in found])