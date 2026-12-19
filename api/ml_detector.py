from datetime import datetime, timedelta, timezone

import pandas as pd
from sklearn.ensemble import IsolationForest

from api import db

LOOKBACK = 240   # minutes of data to use
MIN_ROWS = 60    # stay silent until we have this many minutes


def build_table(project_id, until, lookback=LOOKBACK):
    with db.pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT date_trunc('minute', timestamp) AS minute, template, COUNT(*)
            FROM logs
            WHERE project_id = %s AND template IS NOT NULL
              AND timestamp >= %s AND timestamp < %s
            GROUP BY minute, template
            """,
            (project_id, until - timedelta(minutes=lookback), until),
        ).fetchall()
    if not rows:
        return None
    df = pd.DataFrame(rows, columns=["minute", "template", "count"])
    table = df.pivot(index="minute", columns="template", values="count").fillna(0)
    return table.iloc[1:]   # drop the first minute, it may be partial


def detect_ml(project_id, until=None):
    if until is None:
        until = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    table = build_table(project_id, until)
    if table is None or len(table) < MIN_ROWS:
        return None

    train, newest = table.iloc[:-1], table.iloc[[-1]]
    model = IsolationForest(n_estimators=100, contamination=0.02, random_state=42)
    model.fit(train)

    if model.predict(newest)[0] != -1:
        return None

    mean, std = train.mean(), train.std().clip(lower=1.0)
    z = ((newest.iloc[0] - mean) / std)
    top = z.reindex(z.abs().sort_values(ascending=False).index)[:3]
    changes = [
        {"template": t, "count": int(newest.iloc[0][t]), "mean": round(float(mean[t]), 1), "z": round(float(v), 1)}
        for t, v in top.items()
    ]
    return newest.index[0], float(model.score_samples(newest)[0]), changes