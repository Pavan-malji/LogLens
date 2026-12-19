from datetime import timedelta

from api import db, explainer, ml_detector

with db.pool.connection() as conn:
    pid = conn.execute("SELECT id FROM projects WHERE name='history-demo'").fetchone()[0]
    first = conn.execute(
        "SELECT MIN(date_trunc('minute', timestamp)) FROM logs WHERE project_id=%s", (pid,)
    ).fetchone()[0]

# Part 1: detection test (3 planted incidents + 1 normal minute)
for m in (100, 131, 161, 50):
    until = first + timedelta(minutes=m + 1)   # target = minute m
    print(m, ml_detector.detect_ml(pid, until))

# Part 2: save the minute-131 incident and explain it with the LLM
result = ml_detector.detect_ml(pid, first + timedelta(minutes=132))
if result:
    minute, score, changes = result
    incident_id = db.save_ml_incident(pid, minute, score, changes)
    print("saved id:", incident_id)       # None means it was already saved
    if incident_id:
        summary = explainer.explain(changes)
        if summary:
            db.set_ml_summary(incident_id, summary)
            print("summary:", summary)
else:
    print("minute 131 was not flagged this time")