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


