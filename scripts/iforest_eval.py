import pandas as pd
from sklearn.ensemble import IsolationForest

from api import db

with db.pool.connection() as conn:
    pid = conn.execute("SELECT id FROM projects WHERE name='history-demo'").fetchone()[0]
    rows = conn.execute(
        """
        SELECT date_trunc('minute', timestamp) AS minute, template, COUNT(*)
        FROM logs WHERE project_id = %s GROUP BY minute, template
        """, (pid,),
    ).fetchall()

df = pd.DataFrame(rows, columns=["minute", "template", "count"])
table = df.pivot(index="minute", columns="template", values="count").fillna(0)
table = table.iloc[1:-1]            # drop partial first/last minutes
table = table.reset_index(drop=True)
print(table.shape)
print(table.head())

model = IsolationForest(n_estimators=100, contamination=0.04, random_state=42)
model.fit(table)
table["flag"] = model.predict(table.drop(columns=[], errors="ignore"))
print("flagged minutes:", list(table.index[table["flag"] == -1]))