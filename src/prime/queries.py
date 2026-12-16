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


def load_channel_summary(engine, start, end):
    """Расходы и выручка от клиентов, зарегистрированных за период."""
    sql = text("""
        WITH new_clients AS (
            SELECT client_id, registered_at,
                   COALESCE(acquisition_channel, 'без канала') AS channel
            FROM prime.clients
            WHERE registered_at >= :start AND registered_at < :end
        ), acquired AS (
            SELECT channel, COUNT(*) AS new_clients
            FROM new_clients
            GROUP BY channel
        ), spend AS (
            SELECT COALESCE(channel, 'без канала') AS channel,
                   SUM(amount) AS marketing_spend
            FROM prime.marketing_spend
            WHERE spend_date >= CAST(:start AS date)
              AND spend_date < CAST(:end AS date)
            GROUP BY 1
        ), cohort AS (
            SELECT c.channel, SUM(p.amount) AS cohort_revenue
            FROM new_clients c
            JOIN prime.subscriptions s ON s.owner_client_id = c.client_id
            JOIN prime.payments p ON p.subscription_id = s.subscription_id
            WHERE p.paid_at >= :start AND p.paid_at < :end
              AND p.paid_at >= c.registered_at AND p.status = 'success'
            GROUP BY c.channel
        )
        SELECT COALESCE(a.channel, m.channel) AS channel,
               COALESCE(a.new_clients, 0) AS new_clients,
               m.marketing_spend,
               COALESCE(c.cohort_revenue, 0) AS cohort_revenue
        FROM acquired a
        FULL JOIN spend m ON a.channel = m.channel
        LEFT JOIN cohort c ON c.channel = COALESCE(a.channel, m.channel)
        ORDER BY channel
    """)
    with engine.connect() as conn:
        return pd.read_sql_query(
            sql, conn, params={"start": start, "end": end}, coerce_float=False
        )
