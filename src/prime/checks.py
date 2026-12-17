from datetime import timedelta
from decimal import Decimal

import pandas as pd


def as_frame(inputs, name):
    value = inputs[name]
    return pd.DataFrame(value["data"], columns=value["columns"])


def check_quality(inputs, start, end):
    daily = as_frame(inputs, "payment_quality")
    payments = as_frame(inputs, "payments")
    churn = as_frame(inputs, "churn").iloc[0]
    cancellations = as_frame(inputs, "cancellation_channels")
    subscriptions = as_frame(inputs, "subscription_quality").iloc[0]
    expected = {(start + timedelta(days=i)).isoformat() for i in range((end - start).days)}
    missing = sorted(expected - set(daily["day"]))
    incomplete = daily.loc[daily["hours_present"] < 24, "day"].tolist()
    checks = []

    def add(name, ok, detail, days=None):
        checks.append({"name": name, "ok": bool(ok), "detail": detail, "days": days or []})

    add("payment_dates", not missing, "Пропущенные дни: " + (", ".join(missing) or "нет"), missing)
    add("payment_hours", not incomplete, "Дни с неполным покрытием 24 часов: " + (", ".join(incomplete) or "нет"), incomplete)

    for column, name, label in [
        ("duplicate_ids", "payment_ids", "Повторные или пустые идентификаторы платежей"),
        ("bad_amounts", "payment_amounts", "Некорректные суммы успешных платежей"),
        ("bad_statuses", "payment_statuses", "Неизвестные статусы платежей"),
        ("orphan_payments", "payment_links", "Платежи без подписки"),
    ]:
        count = int(daily[column].sum())
        days = daily.loc[daily[column] > 0, "day"].tolist()
        add(name, count == 0, f"{label}: {count}", days)

    bad_intervals = int(subscriptions["bad_intervals"])
    add("subscription_dates", bad_intervals == 0, f"Некорректные интервалы подписок: {bad_intervals}")
    orphans = int(subscriptions["orphan_subscriptions"])
    add("subscription_links", orphans == 0, f"Подписки без клиента: {orphans}")

    successful_amounts = payments.loc[payments["status"] == "success", "total_amount"].dropna()
    revenue = sum((Decimal(str(amount)) for amount in successful_amounts), Decimal("0"))
    source_revenue = sum((Decimal(str(amount)) for amount in daily["revenue"].dropna()), Decimal("0"))
    amount_difference = round(revenue - source_revenue, 2)
    payment_difference = int(payments["payment_count"].sum()) - int(daily["payment_count"].sum())
    add("payment_reconciliation", amount_difference == 0 and payment_difference == 0,
        f"Разница в выручке: {amount_difference:.2f} руб.; в числе платежей: {payment_difference}")

    cancellation_difference = int(cancellations["ended_subscriptions"].sum()) - int(churn["ended_subscriptions"])
    add("cancellation_reconciliation", cancellation_difference == 0,
        f"Разница в количестве завершений: {cancellation_difference}")
    return checks
