import statistics

from api import db

def counts_per_minute(project_id):
    with db.pool.connection() as conn:
        rows=conn.execute(
            """
            SELECT data_trunc('minute',timestamp) AS minute,template,COUNT(*)
            FROM logs
            WHERE project_id=%s AND template IS NOT NULL
            GROUP  BY minute,template
            ORDER BY minute
            """,(project_id),
        ).fetchall()
    data={}
    for minute,template,count in rows:
        data.setdefault(template,{})[minute]=count
    return data

import statistics

from api import db


def counts_per_minute(project_id):
    with db.pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT date_trunc('minute', timestamp) AS minute, template, COUNT(*)
            FROM logs
            WHERE project_id = %s AND template IS NOT NULL
            GROUP BY minute, template
            ORDER BY minute
            """,
            (project_id,),
        ).fetchall()
    data = {}  # template -> {minute: count}
    for minute, template, count in rows:
        data.setdefault(template, {})[minute] = count
    return data

def detect(project_id, target_minute, history_minutes, z_limit=3.0, min_count=20):
    data = counts_per_minute(project_id)
    active = active_minutes(project_id)
    history_minutes = [m for m in history_minutes if m in active]
    if len(history_minutes) < 5:   # not enough history to judge yet
        return []
    anomalies = []
    for template, per_minute in data.items():
        current = per_minute.get(target_minute, 0)
            # Get the minutes that have been flagged as incidents
        flagged = db.incident_minutes(project_id, template)
        clean = [m for m in history_minutes if m not in flagged]
        if len(clean) < 5:
            continue
        history = [per_minute.get(m, 0) for m in clean]

        mean = statistics.mean(history)
        std = max(statistics.pstdev(history), 1.0)  # floor avoids divide by zero
        z = (current - mean) / std
        if z > z_limit and current >= min_count:
            anomalies.append((template, current, round(mean, 1), round(z, 1)))
    return sorted(anomalies, key=lambda a: -a[3])

def active_minutes(project_id):
    with db.pool.connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT date_trunc('minute', timestamp) FROM logs WHERE project_id = %s",
            (project_id,),
        ).fetchall()
    return {r[0] for r in rows}