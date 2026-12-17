import logging
from datetime import date, timedelta

from prime.checks import as_frame, check_quality
from prime.data_loading import load_inputs
from prime.factors import calculate_factors
from prime.metrics import (
    calculate_payment_metrics,
    calculate_failed_payment_rate,
    calculate_subscription_metrics,
    calculate_churn_metrics,
    calculate_revenue_per_subscription,
    calculate_channel_metrics,
)
from prime.storage import DEFAULT_DB, read_inputs, save_inputs, save_report


FIRST_DAY = date(2025, 1, 6)
LAST_DAY = date(2026, 8, 30)


def calculate_period(inputs, start, end):
    checks = check_quality(inputs, start, end)
    quality_ok = all(check["ok"] for check in checks)
    result = {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "available": True,
        "quality_ok": quality_ok,
        "checks": checks,
        "metrics": None,
        "channels": [],
        "cancellations_by_channel": [],
    }
    for check in checks:
        level = logging.INFO if check["ok"] else logging.WARNING
        logging.log(level, "%s — %s: %s: %s", start, end, check["name"], check["detail"])
    if not quality_ok:
        return result

    payments = as_frame(inputs, "payments")
    metrics = calculate_payment_metrics(payments, "success")
    metrics["revenue"] = round(float(metrics["revenue"]), 2)
    if metrics["average_payment"] is not None:
        metrics["average_payment"] = float(metrics["average_payment"])
    failed_rate = calculate_failed_payment_rate(payments)
    metrics["failed_payment_rate"] = float(failed_rate) if failed_rate is not None else None
    metrics.update(calculate_subscription_metrics(as_frame(inputs, "subscriptions")))
    metrics.update(calculate_churn_metrics(as_frame(inputs, "churn")))
    active = metrics["active_subscriptions"]
    metrics["revenue_per_subscription"] = calculate_revenue_per_subscription(metrics["revenue"], active)
    metrics["payments_per_subscription"] = metrics["successful_payments"] / active if active else None
    result["metrics"] = metrics
    result["channels"] = calculate_channel_metrics(as_frame(inputs, "channels"))
    result["cancellations_by_channel"] = as_frame(inputs, "cancellation_channels").to_dict("records")
    return result


def get_period(engine, start, end, path=DEFAULT_DB, refresh=False):
    if start >= end:
        raise ValueError("Начало периода должно быть раньше конца")
    if start < FIRST_DAY or end > LAST_DAY + timedelta(days=1):
        return {
            "start": start.isoformat(), "end": end.isoformat(),
            "available": False, "quality_ok": False, "checks": [],
            "metrics": None, "channels": [], "cancellations_by_channel": [],
        }
    inputs = None if refresh else read_inputs(start, end, path)
    if inputs is None:
        inputs = load_inputs(engine, start, end)
        save_inputs(start, end, inputs, path)
    return calculate_period(inputs, start, end)


def build_report(engine, report_date, path=DEFAULT_DB, refresh=False):
    if isinstance(report_date, str):
        report_date = date.fromisoformat(report_date)
    if not FIRST_DAY < report_date <= LAST_DAY + timedelta(days=1):
        raise ValueError("Дата отчёта вне учебной истории")
    day = get_period(engine, report_date - timedelta(days=1), report_date, path, refresh)
    week = get_period(engine, report_date - timedelta(days=7), report_date, path, refresh)
    previous_week = get_period(engine, report_date - timedelta(days=14),
                               report_date - timedelta(days=7), path, refresh)
    report = {
        "report_date": report_date.isoformat(),
        "day": day,
        "week": week,
        "previous_week": previous_week,
        "factor_analysis": calculate_factors(previous_week, week),
    }
    save_report(report_date, report, path)
    return report
