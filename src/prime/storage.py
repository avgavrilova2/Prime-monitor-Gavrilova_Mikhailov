import json
import sqlite3
from contextlib import closing
from pathlib import Path


DEFAULT_DB = Path("data/prime.sqlite3")


def open_storage(path=DEFAULT_DB):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS analytics_inputs (
                start_date TEXT, end_date TEXT, payload TEXT NOT NULL,
                PRIMARY KEY (start_date, end_date)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS analytics_reports (
                report_date TEXT PRIMARY KEY, payload TEXT NOT NULL
            )
        """)
    return conn


def read_inputs(start, end, path=DEFAULT_DB):
    with closing(open_storage(path)) as conn:
        row = conn.execute(
            "SELECT payload FROM analytics_inputs WHERE start_date = ? AND end_date = ?",
            (start.isoformat(), end.isoformat()),
        ).fetchone()
    return json.loads(row[0]) if row else None


def save_inputs(start, end, inputs, path=DEFAULT_DB):
    with closing(open_storage(path)) as conn, conn:
        conn.execute("""
            INSERT INTO analytics_inputs (start_date, end_date, payload) VALUES (?, ?, ?)
            ON CONFLICT(start_date, end_date) DO UPDATE SET payload = excluded.payload
        """, (start.isoformat(), end.isoformat(), json.dumps(inputs, ensure_ascii=False, allow_nan=False)))


def save_report(report_date, report, path=DEFAULT_DB):
    with closing(open_storage(path)) as conn, conn:
        conn.execute("""
            INSERT INTO analytics_reports (report_date, payload) VALUES (?, ?)
            ON CONFLICT(report_date) DO UPDATE SET payload = excluded.payload
        """, (report_date.isoformat(), json.dumps(report, ensure_ascii=False, allow_nan=False)))


def read_reports(start, end, path=DEFAULT_DB):
    """Возвращает сохранённые отчёты за [start, end), без обращения к PostgreSQL."""
    with closing(open_storage(path)) as conn:
        rows = conn.execute("""
            SELECT payload FROM analytics_reports
            WHERE report_date >= ? AND report_date < ? ORDER BY report_date
        """, (start.isoformat(), end.isoformat())).fetchall()
    return [json.loads(row[0]) for row in rows]
