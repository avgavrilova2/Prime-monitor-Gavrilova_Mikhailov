import os

import pandas as pd
from sqlalchemy import text


def read_period(engine, sql, start, end):
    schema = os.getenv("PRIME_SCHEMA", "prime")
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL TIME ZONE 'UTC'"))
        conn.execute(
            text("SELECT set_config('search_path', quote_ident(CAST(:schema AS text)), true)"),
            {"schema": schema},
        )
        return pd.read_sql_query(
            sql, conn, params={"start": start, "end": end}, coerce_float=False
        )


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
    return read_period(engine, sql, start, end)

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
        FROM subscriptions
        WHERE started_at < :end
    """)
    return read_period(engine, sql, start, end)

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
        FROM subscriptions
    """)
    return read_period(engine, sql, start, end)


def load_channel_summary(engine, start, end):
    """Расходы и выручка от клиентов, зарегистрированных за период."""
    sql = text("""
        WITH new_clients AS (
            SELECT client_id, registered_at,
                   COALESCE(acquisition_channel, 'без канала') AS channel
            FROM clients
            WHERE registered_at >= :start AND registered_at < :end
        ), acquired AS (
            SELECT channel, COUNT(*) AS new_clients
            FROM new_clients
            GROUP BY channel
        ), spend AS (
            SELECT COALESCE(channel, 'без канала') AS channel,
                   SUM(amount) AS marketing_spend
            FROM marketing_spend
            WHERE spend_date >= CAST(:start AS date)
              AND spend_date < CAST(:end AS date)
            GROUP BY 1
        ), cohort AS (
            SELECT c.channel, SUM(p.amount) AS cohort_revenue
            FROM new_clients c
            JOIN subscriptions s ON s.owner_client_id = c.client_id
            JOIN payments p ON p.subscription_id = s.subscription_id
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
    return read_period(engine, sql, start, end)


def load_payment_quality(engine, start, end):
    sql = text("""
        SELECT TO_CHAR(p.paid_at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day,
               COUNT(*) AS payment_count,
               COUNT(DISTINCT EXTRACT(HOUR FROM p.paid_at AT TIME ZONE 'UTC')) AS hours_present,
               COUNT(*) - COUNT(DISTINCT p.payment_id) AS duplicate_ids,
               COUNT(*) FILTER (
                   WHERE p.status = 'success' AND (p.amount IS NULL OR p.amount <= 0)
               ) AS bad_amounts,
               COUNT(*) FILTER (
                   WHERE p.status IS NULL OR p.status NOT IN ('success', 'failed', 'refunded')
               ) AS bad_statuses,
               COUNT(*) FILTER (WHERE s.subscription_id IS NULL) AS orphan_payments,
               COALESCE(SUM(p.amount) FILTER (WHERE p.status = 'success'), 0) AS revenue
        FROM payments p
        LEFT JOIN subscriptions s ON s.subscription_id = p.subscription_id
        WHERE p.paid_at >= :start AND p.paid_at < :end
        GROUP BY 1
        ORDER BY 1
    """)
    return read_period(engine, sql, start, end)


def load_cancellation_channels(engine, start, end):
    sql = text("""
        SELECT COALESCE(c.acquisition_channel, 'без канала') AS channel,
               COUNT(DISTINCT s.subscription_id) AS ended_subscriptions
        FROM subscriptions s
        LEFT JOIN clients c ON c.client_id = s.owner_client_id
        WHERE s.ended_at >= :start AND s.ended_at < :end
        GROUP BY 1
        ORDER BY 2 DESC, 1
    """)
    return read_period(engine, sql, start, end)


def load_subscription_quality(engine, start, end):
    sql = text("""
        SELECT COUNT(*) FILTER (
                   WHERE s.ended_at < s.started_at AND s.ended_at < :end
               ) AS bad_intervals,
               COUNT(*) FILTER (WHERE c.client_id IS NULL) AS orphan_subscriptions
        FROM subscriptions s
        LEFT JOIN clients c ON c.client_id = s.owner_client_id
        WHERE (s.started_at >= :start AND s.started_at < :end)
           OR (s.ended_at >= :start AND s.ended_at < :end)
    """)
    return read_period(engine, sql, start, end)
