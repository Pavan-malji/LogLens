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
    anomalies = []
    for template, per_minute in data.items():
        current = per_minute.get(target_minute, 0)
        history = [per_minute.get(m, 0) for m in history_minutes]
        mean = statistics.mean(history)
        std = max(statistics.pstdev(history), 1.0)  # floor avoids divide by zero
        z = (current - mean) / std
        if z > z_limit and current >= min_count:
            anomalies.append((template, current, round(mean, 1), round(z, 1)))
    return sorted(anomalies, key=lambda a: -a[3])