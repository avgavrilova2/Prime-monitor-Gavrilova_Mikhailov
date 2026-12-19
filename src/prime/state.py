import json
from contextlib import closing
from datetime import date, datetime, timedelta, timezone

from prime import settings
from prime.storage import open_storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_days (
    report_date TEXT PRIMARY KEY, processed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS findings (
    report_date TEXT NOT NULL, key TEXT NOT NULL, kind TEXT NOT NULL,
    title TEXT NOT NULL, message TEXT NOT NULL, is_new INTEGER NOT NULL,
    PRIMARY KEY (report_date, key));
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, report_date TEXT NOT NULL,
    key TEXT NOT NULL, text TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0,
    UNIQUE (report_date, key));
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, mode TEXT NOT NULL, report_date TEXT,
    started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL, error TEXT);
CREATE TABLE IF NOT EXISTS deliveries (
    report_date TEXT PRIMARY KEY, sent_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS photo_deliveries (
    report_date TEXT PRIMARY KEY, sent_at TEXT NOT NULL);
"""

def _conn():
    conn = open_storage(settings.DB_PATH)
    conn.executescript(SCHEMA)
    return conn

def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def last_processed():
    with closing(_conn()) as conn:
        row = conn.execute("SELECT MAX(report_date) FROM processed_days").fetchone()
    return date.fromisoformat(row[0]) if row and row[0] else None


def start_run(mode, report_date):
    with closing(_conn()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO runs (mode, report_date, started_at, status) VALUES (?, ?, ?, 'running')",
            (mode, report_date.isoformat() if report_date else None, _now()))
        return cur.lastrowid


def finish_run(run_id, status, error=None):
    with closing(_conn()) as conn, conn:
        conn.execute("UPDATE runs SET finished_at = ?, status = ?, error = ? WHERE id = ?",
                     (_now(), status, error, run_id))

def commit_day(report_date, findings, new_keys, queue, mark_processed):
    """Всё за день одной транзакцией: сигналы, очередь алёртов, отметка «обработан».

    Если процесс упадёт внутри, откатится всё, и следующий запуск повторит день.
    queue — список (key, text) для отправки; пустой, если отправки нет.
    """
    day = report_date.isoformat()
    with closing(_conn()) as conn, conn:
        conn.execute("DELETE FROM findings WHERE report_date = ?", (day,))
        conn.executemany(
            "INSERT INTO findings (report_date, key, kind, title, message, is_new) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [(day, f["key"], f["kind"], f["title"], f["message"], int(f["key"] in new_keys))
             for f in findings])
        conn.executemany(
            "INSERT OR IGNORE INTO alerts (report_date, key, text) VALUES (?, ?, ?)",
            [(day, key, text) for key, text in queue])
        if mark_processed:
            conn.execute("INSERT OR REPLACE INTO processed_days (report_date, processed_at) "
                         "VALUES (?, ?)", (day, _now()))

def unsent_alerts(up_to):
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT id, text FROM alerts WHERE sent = 0 AND report_date <= ? ORDER BY report_date, id",
            (up_to.isoformat(),)).fetchall()
    return [{"id": r[0], "text": r[1]} for r in rows]


def mark_sent(alert_id):
    with closing(_conn()) as conn, conn:
        conn.execute("UPDATE alerts SET sent = 1 WHERE id = ?", (alert_id,))


def read_findings(start, end):
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT report_date, key, kind, title, message, is_new FROM findings "
            "WHERE report_date >= ? AND report_date < ? ORDER BY report_date, key",
            (start.isoformat(), end.isoformat())).fetchall()
    cols = ["report_date", "key", "kind", "title", "message", "is_new"]
    return [dict(zip(cols, r)) for r in rows]


def read_runs(limit=50):
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT id, mode, report_date, started_at, finished_at, status, error "
            "FROM runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    cols = ["id", "mode", "report_date", "started_at", "finished_at", "status", "error"]
    return [dict(zip(cols, r)) for r in rows]

def mark_processed(report_date):
    with closing(_conn()) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO processed_days (report_date, processed_at) "
                     "VALUES (?, ?)", (report_date.isoformat(), _now()))


def report_sent(report_date):
    with closing(_conn()) as conn:
        row = conn.execute("SELECT 1 FROM deliveries WHERE report_date = ?",
                           (report_date.isoformat(),)).fetchone()
    return row is not None


def mark_report_sent(report_date):
    with closing(_conn()) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO deliveries (report_date, sent_at) VALUES (?, ?)",
                     (report_date.isoformat(), _now()))


def photo_sent(report_date):
    with closing(_conn()) as conn:
        row = conn.execute("SELECT 1 FROM photo_deliveries WHERE report_date = ?",
                           (report_date.isoformat(),)).fetchone()
    return row is not None


def mark_photo_sent(report_date):
    with closing(_conn()) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO photo_deliveries (report_date, sent_at) VALUES (?, ?)",
                     (report_date.isoformat(), _now()))


def recently_alerted(key, report_date, days):
    """Был ли алёрт с таким ключом (отправленный или в очереди) за последние `days` дней."""
    start = (report_date - timedelta(days=days)).isoformat()
    with closing(_conn()) as conn:
        row = conn.execute(
            "SELECT 1 FROM alerts WHERE key = ? AND report_date >= ? AND report_date <= ? LIMIT 1",
            (key, start, report_date.isoformat())).fetchone()
    return row is not None
