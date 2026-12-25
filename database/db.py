import os
import sqlite3
from flask import current_app, g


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


def get_db():
    """Return a per-request SQLite connection with row factory and foreign keys enabled."""
    if "db" not in g:
        db_path = current_app.config["DATABASE_PATH"]
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(exception=None):
    """Close the per-request SQLite connection."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(app):
    """Initialize SQLite schema and seed canonical FINZO categories."""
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
