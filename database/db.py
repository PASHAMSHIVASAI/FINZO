import os
import sqlite3
from flask import current_app, g

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    psycopg2 = None
    RealDictCursor = None


DEFAULT_CATEGORIES = [
    ("Food", "#F97316", "utensils", 1, 1),
    ("Shopping", "#EC4899", "shopping-bag", 0, 2),
    ("Transportation", "#3B82F6", "car", 1, 3),
    ("Rent", "#8B5CF6", "home", 1, 4),
    ("Entertainment", "#F59E0B", "film", 0, 5),
    ("Education", "#06B6D4", "book-open", 1, 6),
    ("Bills", "#EF4444", "file-text", 1, 7),
    ("Healthcare", "#10B981", "heart-pulse", 1, 8),
    ("Other", "#64748B", "layers", 0, 9),
]

class _PgCursorWrapper:
    """Thin wrapper so PostgreSQL cursors behave like sqlite3 cursors."""

    def __init__(self, cursor, lastrowid=None):
        self._cursor = cursor
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def close(self):
        self._cursor.close()


class _PgConnectionWrapper:
    """Allows existing SQLite-style db.execute(..., ?) calls to run on PostgreSQL."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, query, params=None):
        pg_query = query.replace("?", "%s").strip().rstrip(";")
        is_insert = (
            pg_query.upper().startswith("INSERT INTO")
            and "RETURNING" not in pg_query.upper()
            and "ON CONFLICT" not in pg_query.upper()
        )
        if is_insert:
            pg_query = f"{pg_query} RETURNING id"

        cur = self._conn.cursor(cursor_factory=RealDictCursor)
        if params is None:
            cur.execute(pg_query)
        else:
            cur.execute(pg_query, params)

        lastrowid = None
        if is_insert:
            row = cur.fetchone()
            if row and "id" in row:
                lastrowid = row["id"]

        return _PgCursorWrapper(cur, lastrowid=lastrowid)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()



def _is_postgres(config):
    return bool(config.get("DATABASE_URL"))


def get_db():
    """Return a per-request database connection (PostgreSQL if DATABASE_URL is set, else SQLite)."""
    if "db" not in g:
        if _is_postgres(current_app.config):
            if psycopg2 is None:
                raise RuntimeError("psycopg2-binary is required for PostgreSQL connections.")
            raw_conn = psycopg2.connect(current_app.config["DATABASE_URL"])
            g.db = _PgConnectionWrapper(raw_conn)
        else:
            db_path = current_app.config["DATABASE_PATH"]
            os.makedirs(os.path.dirname(db_path), exist_ok=True)
            conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            g.db = conn
    return g.db


def close_db(exception=None):
    """Close the per-request database connection."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(app):
    """Initialize database schema and seed canonical FINZO categories."""
    if _is_postgres(app.config):
        if psycopg2 is None:
            raise RuntimeError("psycopg2-binary is required for PostgreSQL connections.")
        schema_path = os.path.join(os.path.dirname(__file__), "schema_pg.sql")
        with open(schema_path, "r", encoding="utf-8") as f:
            schema_sql = f.read()

        conn = psycopg2.connect(app.config["DATABASE_URL"])
        try:
            with conn.cursor() as cur:
                cur.execute(schema_sql)
                for name, color, icon, is_essential, sort_order in DEFAULT_CATEGORIES:
                    cur.execute(
                        """
                        INSERT INTO categories (name, color, icon, is_essential, sort_order)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT(name) DO UPDATE SET
                            color = EXCLUDED.color,
                            icon = EXCLUDED.icon,
                            is_essential = EXCLUDED.is_essential,
                            sort_order = EXCLUDED.sort_order
                        """,
                        (name, color, icon, is_essential, sort_order),
                    )
            conn.commit()
        finally:
            conn.close()
    else:
        db_path = app.config["DATABASE_PATH"]
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
        with open(schema_path, "r", encoding="utf-8") as f:
            schema_sql = f.read()

        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.executescript(schema_sql)
            for name, color, icon, is_essential, sort_order in DEFAULT_CATEGORIES:
                conn.execute(
                    """
                    INSERT INTO categories (name, color, icon, is_essential, sort_order)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        color = excluded.color,
                        icon = excluded.icon,
                        is_essential = excluded.is_essential,
                        sort_order = excluded.sort_order
                    """,
                    (name, color, icon, is_essential, sort_order),
                )
            conn.commit()
        finally:
            conn.close()


def get_categories():
    """Return all ordered expense categories."""
    db = get_db()
    rows = db.execute(
        "SELECT id, name, color, icon, is_essential, sort_order FROM categories ORDER BY sort_order ASC"
    ).fetchall()
    return [dict(row) for row in rows]
