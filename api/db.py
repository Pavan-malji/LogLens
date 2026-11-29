from psycopg_pool import ConnectionPool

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
            CREATE INDEX IF NOT EXISTS idx_logs_timestamp
            ON logs (timestamp)
        """)


def insert_logs(logs):
    rows = [(l.timestamp, l.service, l.level, l.message) for l in logs]
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO logs (timestamp, service, level, message) VALUES (%s, %s, %s, %s)",
                rows,
            )


def count_logs():
    with pool.connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0]


def latest_logs(n=5):
    with pool.connection() as conn:
        cur = conn.execute(
            "SELECT timestamp, service, level, message FROM logs ORDER BY id DESC LIMIT %s",
            (n,),
        )
        return [
            {"timestamp": r[0], "service": r[1], "level": r[2], "message": r[3]}
            for r in cur.fetchall()
        ]