import pandas as pd
from sqlalchemy import text

def load_payment_summary(engine, start, end):
    """Получает из базы суммы и количество платежей по статусам."""
    sql = text("""
        SELECT
            payments.status AS status,
            COUNT(*) AS payment_count,
            COUNT(amount) AS amounts_present,
            SUM(amount) AS total_amount
        FROM payments
        WHERE paid_at >= :start
          AND paid_at < :end
        GROUP BY payments.status
    """)

    with engine.connect() as conn:
        return pd.read_sql_query(
            sql,
            conn,
            params={"start": start, "end": end},
            coerce_float=False,
        )

def load_subscription_summary(engine, start, end):
    """Получает число новых и активных подписок."""
    sql = text("""
        SELECT
            COUNT(DISTINCT subscription_id) FILTER (
                WHERE started_at >= :start
            ) AS new_subscriptions,
            COUNT(DISTINCT subscription_id) FILTER (
                WHERE ended_at IS NULL OR ended_at >= :end
            ) AS active_subscriptions
        FROM prime.subscriptions
        WHERE started_at < :end
    """)

    with engine.connect() as conn:
        return pd.read_sql_query(
            sql,
            conn,
            params={"start": start, "end": end},
            coerce_float=False,
        )

def load_churn_subscription_summary(engine, start, end):
    """Получает число завершений, базу на начало периода и число ушедших."""
    sql = text("""
        SELECT
            COUNT(DISTINCT subscription_id) FILTER (
                WHERE ended_at >= :start
                  AND ended_at < :end
            ) AS ended_subscriptions,

            COUNT(DISTINCT subscription_id) FILTER (
                WHERE started_at < :start
                  AND (ended_at IS NULL OR ended_at >= :start)
            ) AS active_subscriptions_start,

            COUNT(DISTINCT subscription_id) FILTER (
                WHERE started_at < :start
                  AND ended_at >= :start
                  AND ended_at < :end
            ) AS churned_subscriptions
        FROM prime.subscriptions
    """)

    with engine.connect() as conn:
        return pd.read_sql_query(
            sql,
            conn,
            params={"start": start, "end": end},
            coerce_float=False,
        )
    