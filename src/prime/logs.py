import logging
import re
from logging.handlers import RotatingFileHandler

from prime import settings

_configured = False

class RedactingFormatter(logging.Formatter):
    def format(self, record):
        text = super().format(record)
        for secret in (settings.TELEGRAM_TOKEN,):
            if secret:
                text = text.replace(secret, "***")
        text = re.sub(r"(://[^:/\s]+:)[^@\s]+@", r"\1***@", text)
        text = re.sub(r"bot\d+:[\w-]+", "bot***", text)
        return text

def setup_logging(console=True):
    global _configured
    if _configured:
            return
    settings.LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    formatter = RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handlers = [RotatingFileHandler(settings.LOG_PATH, maxBytes=2_000_000,
                                    backupCount=5, encoding="utf-8")]
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.WARNING)
        handlers.append(console_handler)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in handlers:
        handler.setFormatter(formatter)
        root.addHandler(handler)
    for noisy in ("urllib3", "sqlalchemy.engine", "matplotlib"):
            logging.getLogger(noisy).setLevel(logging.WARNING)
    _configured = True