import json
import logging
from datetime import datetime, time, timezone

from prime.queries import (
    load_payment_summary,
    load_subscription_summary,
    load_churn_subscription_summary,
    load_channel_summary,
    load_payment_quality,
    load_cancellation_channels,
    load_subscription_quality,
)


def load_inputs(engine, start, end):
    """Загружает агрегаты за период [start, end) в UTC."""
    if start >= end:
        raise ValueError("Начало периода должно быть раньше конца")
    start_at = datetime.combine(start, time.min, timezone.utc)
    end_at = datetime.combine(end, time.min, timezone.utc)
    queries = {
        "payments": load_payment_summary,
        "subscriptions": load_subscription_summary,
        "churn": load_churn_subscription_summary,
        "channels": load_channel_summary,
        "payment_quality": load_payment_quality,
        "cancellation_channels": load_cancellation_channels,
        "subscription_quality": load_subscription_quality,
    }
    result = {}
    for name, query in queries.items():
        frame = query(engine, start_at, end_at)
        result[name] = json.loads(frame.to_json(orient="split", date_format="iso", double_precision=15))
        logging.info("Период %s — %s: %s, строк агрегатов: %s", start, end, name, len(frame))
    return result
