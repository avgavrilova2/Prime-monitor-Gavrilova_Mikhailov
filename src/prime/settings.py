import os
from datetime import date
from pathlib import Path
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))

def _env(name, default):
    return os.environ.get(name, default)

DB_PATH = Path(_env("PRIME_DB_PATH", "data/prime.sqlite3"))
LOG_PATH = Path(_env("PRIME_LOG_PATH", "logs/prime.log"))

REPLAY_START = date.fromisoformat(_env("PRIME_REPLAY_START", "2026-03-01"))
LAST_DAY = date.fromisoformat(_env("PRIME_LAST_REPORT_DATE", "2026-08-31"))

TELEGRAM_TOKEN = _env("TELEGRAM_BOT_TOKEN", None)
TELEGRAM_CHAT_ID = _env("TELEGRAM_CHAT_ID", None)

# Пороги алёртов
BASELINE_WEEKS = int(_env("ALERT_BASELINE_WEEKS", "8"))
MIN_BASELINE_POINTS = int(_env("ALERT_MIN_POINTS", "4"))
Z_THRESHOLD = float(_env("ALERT_Z", "6"))
CANCEL_MIN_RATIO = float(_env("ALERT_CANCEL_RATIO", "1.5"))
REVENUE_MIN_DROP = float(_env("ALERT_REVENUE_DROP", "0.2"))
FAILED_MIN_ABS = float(_env("ALERT_FAILED_ABS", "0.03"))
REPEAT_WINDOW_DAYS = int(_env("ALERT_REPEAT_DAYS", "3"))
VOLUME_MIN_DROP = float(_env("ALERT_VOLUME_DROP", "0.3"))