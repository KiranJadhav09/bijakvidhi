import psycopg
from psycopg.rows import dict_row

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer text NOT NULL,
    details text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
)
"""


class PostgresStore:
    def __init__(self, url: str):
        self.url = url

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(self.url, row_factory=dict_row, connect_timeout=5)

    def create_tables(self) -> None:
        with self.connect() as db:
            db.execute(SCHEMA)

    def add(self, customer: str, details: str) -> dict:
        with self.connect() as db:
            return db.execute(
                "INSERT INTO requests (customer, details) VALUES (%s, %s) RETURNING *",
                (customer, details),
            ).fetchone()

    def recent(self, limit: int = 50) -> list[dict]:
        with self.connect() as db:
            return db.execute(
                "SELECT * FROM requests ORDER BY id DESC LIMIT %s", (limit,)
            ).fetchall()
