from psycopg_pool import ConnectionPool
import json
DATABASE_URL = "postgresql://loglens:loglens_dev_pw@localhost:5432/loglens"

pool = ConnectionPool(DATABASE_URL, min_size=2, max_size=10, open=True)


def init_db():
    with pool.connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id BIGSERIAL PRIMARY KEY,
                timestamp TIMESTAMPTZ NOT NULL,
                service TEXT NOT NULL,
                level TEXT NOT NULL,
                message TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                key_hash TEXT NOT NULL UNIQUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        #table for incidents
        conn.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                id BIGSERIAL PRIMARY KEY,
                project_id INT NOT NULL REFERENCES projects(id),
                minute TIMESTAMPTZ NOT NULL,
                template TEXT NOT NULL,
                count INT NOT NULL,
                mean DOUBLE PRECISION NOT NULL,
                z DOUBLE PRECISION NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                UNIQUE (project_id, minute, template)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ml_incidents (
                id BIGSERIAL PRIMARY KEY,
                project_id INT NOT NULL REFERENCES projects(id),
                minute TIMESTAMPTZ NOT NULL,
                score DOUBLE PRECISION NOT NULL,
                top_changes JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                UNIQUE (project_id, minute)
            )
        """)
         # 3. patch for databases where logs already existed
        conn.execute("""
            ALTER TABLE logs
            ADD COLUMN IF NOT EXISTS project_id INT REFERENCES projects(id)
        """)
        conn.execute("""
            ALTER TABLE logs ADD COLUMN IF NOT EXISTS template TEXT
        """)
        conn.execute("ALTER TABLE ml_incidents ADD COLUMN IF NOT EXISTS summary TEXT")
        # 4. indexes
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_logs_project_time
            ON logs (project_id, timestamp)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_logs_timestamp
            ON logs (timestamp)
        """)

#before, each batch of 100 logs became 100 separate INSERT statements.
 
# def insert_logs(logs):
#     rows = [(l.timestamp, l.service, l.level, l.message) for l in logs]
#     with pool.connection() as conn:
#         with conn.cursor() as cur:
#             cur.executemany(
#                 "INSERT INTO logs (timestamp, service, level, message) VALUES (%s, %s, %s, %s)",
#                 rows,
#             )

#now bulk loading math stream all the rows in one go 

def insert_logs(rows):
    # rows: list of (project_id, timestamp, service, level, message)
    with pool.connection() as conn:
        with conn.cursor() as cur:
            with cur.copy(
                "COPY logs (project_id, timestamp, service, level, message,template) FROM STDIN"
            ) as copy:
                for row in rows:
                    copy.write_row(row)

def count_logs(project_id):
    with pool.connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM logs WHERE project_id = %s", (project_id,)).fetchone()[0]


def latest_logs(project_id, n=5):
    with pool.connection() as conn:
        cur = conn.execute(
            "SELECT timestamp, service, level, message FROM logs WHERE project_id = %s ORDER BY id DESC LIMIT %s",
            (project_id, n),
        )
        return [
            {"timestamp": r[0], "service": r[1], "level": r[2], "message": r[3]}
            for r in cur.fetchall()
        ]
def create_project(name, key_hash):
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO projects (name, key_hash) VALUES (%s, %s) RETURNING id",
            (name, key_hash),
        ).fetchone()
        return row[0]
def get_project_by_key_hash(key_hash):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT id, name FROM projects WHERE key_hash = %s",
            (key_hash,),
        ).fetchone()
    return {"id": row[0], "name": row[1]} if row else None
def list_project_ids():
    with pool.connection() as conn:
        return [r[0] for r in conn.execute("SELECT id FROM projects").fetchall()]


def save_incident(project_id, minute, template, count, mean, z):
    with pool.connection() as conn:
        conn.execute(
            """
            INSERT INTO incidents (project_id, minute, template, count, mean, z)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (project_id, minute, template) DO NOTHING
            """,
            (project_id, minute, template, count, mean, z),
        )
def incident_minutes(project_id, template):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT minute FROM incidents WHERE project_id = %s AND template = %s",
            (project_id, template),
        ).fetchall()
    return {r[0] for r in rows}

def list_incidents(project_id,limit=50):
    with pool.connection() as conn:
        rows=conn.execute(
        """SELECT minute,template,count,mean,z FROM incidents
            WHERE project_id=%s
            ORDER BY minute DESC,Z DESC 
            LIMIT %s
        """,(project_id,limit)
        ).fetchall()
    return [{"minute":r[0],"template":r[1],"count":r[2],"mean":r[3],"z":r[4]} for r in rows]

def save_ml_incident(project_id, minute, score, top_changes):
    with pool.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO ml_incidents (project_id, minute, score, top_changes)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (project_id, minute) DO NOTHING
            RETURNING id
            """,
            (project_id, minute, score, json.dumps(top_changes)),
        ).fetchone()
    return row[0] if row else None      # None means it already existed


def set_ml_summary(incident_id, summary):
    with pool.connection() as conn:
        conn.execute("UPDATE ml_incidents SET summary = %s WHERE id = %s", (summary, incident_id))


def summaries_today():
    with pool.connection() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM ml_incidents WHERE summary IS NOT NULL AND created_at > now() - interval '1 day'"
        ).fetchone()[0]

def list_ml_incidents(project_id, limit=50):
    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT minute, score, top_changes, summary
            FROM ml_incidents
            WHERE project_id = %s
            ORDER BY minute DESC
            LIMIT %s
            """,
            (project_id, limit),
        ).fetchall()
    return [
        {"minute": r[0], "score": r[1], "top_changes": r[2], "summary": r[3]}
        for r in rows
    ]