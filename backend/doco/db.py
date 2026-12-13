"""Thin layer over sqlite3. One connection per thread, WAL mode."""
import sqlite3
import threading
import time
from contextlib import contextmanager

from .config import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'member',
  ai_enabled INTEGER NOT NULL DEFAULT 1,
  disabled INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY,
  owner_id INTEGER NOT NULL REFERENCES users(id),
  private INTEGER NOT NULL DEFAULT 0,
  title TEXT NOT NULL,
  doc_type TEXT NOT NULL DEFAULT 'other',
  correspondent TEXT NOT NULL DEFAULT '',
  doc_date TEXT,
  expiry_date TEXT,
  amount TEXT NOT NULL DEFAULT '',
  tags TEXT NOT NULL DEFAULT '[]',
  summary TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  original_name TEXT NOT NULL,
  mime TEXT NOT NULL,
  size INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  pages INTEGER NOT NULL DEFAULT 0,
  text TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'queued',
  error TEXT NOT NULL DEFAULT '',
  sorted_by TEXT NOT NULL DEFAULT '',
  locked TEXT NOT NULL DEFAULT '[]',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  deleted_at REAL
);
CREATE INDEX IF NOT EXISTS documents_owner ON documents(owner_id, deleted_at);
CREATE INDEX IF NOT EXISTS documents_sha ON documents(sha256);

CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
  title, correspondent, tags, summary, notes, text,
  content='documents', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents BEGIN
  INSERT INTO documents_fts(rowid, title, correspondent, tags, summary, notes, text)
  VALUES (new.id, new.title, new.correspondent, new.tags, new.summary, new.notes, new.text);
END;
CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents BEGIN
  INSERT INTO documents_fts(documents_fts, rowid, title, correspondent, tags, summary, notes, text)
  VALUES ('delete', old.id, old.title, old.correspondent, old.tags, old.summary, old.notes, old.text);
END;
CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE ON documents BEGIN
  INSERT INTO documents_fts(documents_fts, rowid, title, correspondent, tags, summary, notes, text)
  VALUES ('delete', old.id, old.title, old.correspondent, old.tags, old.summary, old.notes, old.text);
  INSERT INTO documents_fts(rowid, title, correspondent, tags, summary, notes, text)
  VALUES (new.id, new.title, new.correspondent, new.tags, new.summary, new.notes, new.text);
END;

-- Folders a person has closed to the rest of the family. A folder is a type.
CREATE TABLE IF NOT EXISTS private_folders (
  owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  doc_type TEXT NOT NULL,
  PRIMARY KEY (owner_id, doc_type)
);
CREATE TABLE IF NOT EXISTS providers (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL,
  base_url TEXT NOT NULL,
  model TEXT NOT NULL,
  api_key TEXT NOT NULL DEFAULT '',
  effort TEXT NOT NULL DEFAULT '',
  enabled INTEGER NOT NULL DEFAULT 1,
  is_default INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS drive_accounts (
  id INTEGER PRIMARY KEY,
  email TEXT NOT NULL,
  refresh_token TEXT NOT NULL,
  folders TEXT NOT NULL DEFAULT '{}',
  error TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL
);
-- What has been copied where. document_id survives purging on purpose.
CREATE TABLE IF NOT EXISTS copies (
  document_id INTEGER NOT NULL,
  target TEXT NOT NULL,
  path TEXT NOT NULL,
  signature TEXT NOT NULL,
  remote_id TEXT NOT NULL DEFAULT '',
  error TEXT NOT NULL DEFAULT '',
  updated_at REAL NOT NULL,
  PRIMARY KEY (document_id, target)
);
"""

_local = threading.local()


def connect() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None or getattr(_local, "path", None) != config.db_path:
        config.prepare()
        conn = sqlite3.connect(config.db_path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        _local.conn, _local.path = conn, config.db_path
    return conn


def init() -> None:
    connect().executescript(SCHEMA)
    # Early installs had opt-in sharing instead of opt-in privacy.
    columns = {r["name"] for r in query("PRAGMA table_info(documents)")}
    if "private" not in columns:
        execute("ALTER TABLE documents ADD COLUMN private INTEGER NOT NULL DEFAULT 0")
    if "shared" in columns:
        execute("ALTER TABLE documents DROP COLUMN shared")


def query(sql: str, *args) -> list[sqlite3.Row]:
    return connect().execute(sql, args).fetchall()


def one(sql: str, *args) -> sqlite3.Row | None:
    return connect().execute(sql, args).fetchone()


def execute(sql: str, *args) -> int:
    return connect().execute(sql, args).lastrowid


def insert(table: str, **values) -> int:
    cols = ", ".join(values)
    marks = ", ".join("?" * len(values))
    return execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", *values.values())


def update(table: str, row_id: int, **values) -> None:
    if not values:
        return
    sets = ", ".join(f"{k} = ?" for k in values)
    execute(f"UPDATE {table} SET {sets} WHERE id = ?", *values.values(), row_id)


@contextmanager
def transaction():
    conn = connect()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def get_setting(key: str, default: str = "") -> str:
    row = one("SELECT value FROM settings WHERE key = ?", key)
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        key,
        value,
    )


def now() -> float:
    return time.time()
