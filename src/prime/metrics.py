"""Метрики подписки ПРАЙМ.

Пока всё на чистом Python: pandas начинается с темы 03. Функции здесь
принимают список словарей — ровно то, что отдаёт база через fetchall()
и что приходит из внешнего API.
"""
def calculate_payment_metrics(summary, success_status):
    """Считает показатели по успешным платежам."""
    successful = summary.loc[summary["status"].eq(success_status)]

    if successful.empty:
        return {
            "revenue": 0,
            "successful_payments": 0,
            "average_payment": None,
        }

    row = successful.iloc[0]
    payment_count = int(row["payment_count"])
    amounts_present = int(row["amounts_present"])

    revenue = row["total_amount"] if amounts_present else None
    average_payment = revenue / amounts_present if amounts_present else None

    return {
        "revenue": revenue,
        "successful_payments": payment_count,
        "average_payment": average_payment,
    }

def calculate_failed_payment_rate(summary):
    failed_count = summary.loc[
        summary["status"] =="failed", "payment_count"
    ].sum()

    total_count = summary.loc[
        summary["status"].isin(["failed", "success", "refunded"]),
        "payment_count",
    ].sum()

    if total_count == 0:
        return None

    return failed_count / total_count

def calculate_subscription_metrics(summary):
    """Считает показатели новых и активных подписок."""

    row = summary.iloc[0]

    new_subscriptions = int(row["new_subscriptions"])
    active_subscriptions = int(row["active_subscriptions"])

    return {
        "new_subscriptions": new_subscriptions,
        "active_subscriptions": active_subscriptions }

def calculate_churn_metrics(summary):
    """Считаем количество отменненных подписок и долю оттока"""

    row = summary.iloc[0]

    ended = int(row["ended_subscriptions"])
    active_start = int(row["active_subscriptions_start"])
    churned = int(row["churned_subscriptions"])

    return {
        "ended_subscriptions": ended,
        "active_subscriptions_start": active_start,
        "churned_subscriptions": churned,
        "churn_rate": churned / active_start if active_start > 0 else None,
    }

def calculate_revenue_per_subscription(revenue, active_subscriptions):
    if revenue is None or active_subscriptions == 0:
        return None
    return revenue / active_subscriptions


def calculate_channel_metrics(summary):
    import pandas as pd

    result = []
    for row in summary.to_dict("records"):
        clients = int(row["new_clients"])
        spend = row["marketing_spend"]
        spend = None if pd.isna(spend) else float(spend)
        revenue = float(row["cohort_revenue"])
        result.append({
            "channel": row["channel"],
            "new_clients": clients,
            "marketing_spend": spend,
            "cohort_revenue": revenue,
            "cac": spend / clients if spend is not None and clients else None,
            "ltv_observed": revenue / clients if clients else None,
        })
    return result
