import json
import sqlite3
from pathlib import Path

from flask import current_app, g


SCHEMA = """
CREATE TABLE IF NOT EXISTS prompts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX IF NOT EXISTS prompts_created_at_idx ON prompts(created_at DESC, id DESC);
"""


def init_app(app):
    app.teardown_appcontext(close_db)


def get_db():
    if "db" not in g:
        db_path = Path(current_app.config["DATABASE"]).expanduser()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(db_path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = 5000")
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
        db.commit()
        g.db = db
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def list_prompts():
    rows = get_db().execute(
        "SELECT id, title, description, content, category, tags_json, created_at "
        "FROM prompts ORDER BY created_at DESC, id DESC"
    )
    return [_serialize_prompt(row) for row in rows]


def create_prompt(prompt):
    db = get_db()
    with db:
        cursor = db.execute(
            "INSERT INTO prompts (title, description, content, category, tags_json) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                prompt["title"],
                prompt["description"],
                prompt["content"],
                prompt["category"],
                json.dumps(prompt["tags"]),
            ),
        )
        row = db.execute(
            "SELECT id, title, description, content, category, tags_json, created_at "
            "FROM prompts WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return _serialize_prompt(row)


def delete_prompt(prompt_id):
    db = get_db()
    with db:
        cursor = db.execute("DELETE FROM prompts WHERE id = ?", (prompt_id,))
    return cursor.rowcount > 0


def _serialize_prompt(row):
    prompt = dict(row)
    prompt["tags"] = json.loads(prompt.pop("tags_json"))
    return prompt
