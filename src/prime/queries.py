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