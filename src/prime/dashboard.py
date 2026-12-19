"""Дашборд мониторинга ПРАЙМ. Читает только локальную SQLite, к учебной базе не обращается.

Запуск: uv run streamlit run src/prime/dashboard.py
"""

from datetime import date, timedelta

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from prime import settings, state
from prime.factors import plot_waterfall
from prime.storage import read_reports

METRICS = {
    "revenue": "Выручка, ₽",
    "successful_payments": "Успешные платежи",
    "average_payment": "Средний платёж, ₽",
    "failed_payment_rate": "Доля неуспешных платежей",
    "new_subscriptions": "Новые подписки",
    "ended_subscriptions": "Завершившиеся подписки",
    "active_subscriptions": "Активные подписки",
    "churn_rate": "Отток",
    "revenue_per_subscription": "Выручка на подписку, ₽",
}
PERIODS = {"day": "День", "week": "7 дней"}
CHECK_PERIODS = {"day": "день", "week": "неделя", "previous_week": "пред. неделя"}

st.set_page_config(page_title="Мониторинг ПРАЙМ", layout="wide")


@st.cache_data(ttl=60)
def load_reports():
    return read_reports(date(2025, 1, 1), date(2027, 1, 1), settings.DB_PATH)


def event_day(report):
    """Отчёт за дату D описывает события дня D-1."""
    return date.fromisoformat(report["report_date"]) - timedelta(days=1)


st.title("Мониторинг подписки ПРАЙМ")
reports = load_reports()
if not reports:
    st.warning("В локальной базе нет отчётов. Сначала выполните: "
               "`uv run prime backfill --start 2026-03-01 --end 2026-03-31`")
    st.stop()

dates = [date.fromisoformat(r["report_date"]) for r in reports]
chosen = st.sidebar.date_input("Даты отчётов", value=(dates[0], dates[-1]),
                               min_value=dates[0], max_value=dates[-1])
if len(chosen) != 2:
    st.info("Выберите начальную и конечную дату.")
    st.stop()
start, end = chosen
selected = [r for r in reports if start <= date.fromisoformat(r["report_date"]) <= end]
if not selected:
    st.warning("В выбранном периоде нет сохранённых отчётов. Выберите другие даты.")
    st.stop()
st.sidebar.caption(f"Отчётов в периоде: {len(selected)} из {len(reports)}")

tab_metrics, tab_quality, tab_alerts, tab_factors, tab_runs = st.tabs(
    ["Метрики", "Проверки данных", "Аномалии", "Факторный анализ", "Запуски"])

# --- Метрики ---------------------------------------------------------------
with tab_metrics:
    left, right = st.columns([3, 1])
    metric = left.selectbox("Показатель", list(METRICS), format_func=METRICS.get)
    period = right.radio("Период расчёта", list(PERIODS), format_func=PERIODS.get, horizontal=True)

    rows = []
    for r in selected:
        block = r[period]
        m = block["metrics"] if block["quality_ok"] else None
        rows.append({"date": event_day(r), "value": m.get(metric) if m else None,
                     "quality_ok": block["quality_ok"]})
    df = pd.DataFrame(rows).set_index("date")
    df["value"] = pd.to_numeric(df["value"])
    if df["value"].notna().any():
        st.line_chart(df["value"])
    else:
        st.info("За выбранный период нет достоверных значений.")
    gaps = int((~df["quality_ok"]).sum())
    if gaps:
        st.caption(f"Пропуски на графике ({gaps}): данные этих периодов не прошли проверки качества, "
                   "метрики для них не рассчитывались.")

    usd = pd.DataFrame([{"date": event_day(r), "USD": r["external"]["usd"]}
                        for r in selected if (r.get("external") or {}).get("available")])
    if not usd.empty:
        st.subheader("Курс USD (ЦБ РФ)")
        st.line_chart(usd.set_index("date")["USD"])

# --- Проверки данных -------------------------------------------------------
with tab_quality:
    rows = [{"Дата отчёта": r["report_date"], "Период": label, "Проверка": c["name"],
             "Пройдена": c["ok"], "Детали": c["detail"]}
            for r in selected for key, label in CHECK_PERIODS.items() for c in r[key]["checks"]]
    qdf = pd.DataFrame(rows)
    if qdf.empty:
        st.info("Нет результатов проверок.")
    else:
        bad = qdf[~qdf["Пройдена"]]
        c1, c2 = st.columns(2)
        c1.metric("Выполнено проверок", len(qdf))
        c2.metric("Не пройдено", len(bad))
        if bad.empty:
            st.success("Все проверки за выбранный период пройдены.")
        else:
            st.bar_chart(bad.groupby("Проверка").size())
            st.dataframe(bad.drop(columns="Пройдена"), use_container_width=True, hide_index=True)
        with st.expander("Все проверки за одну дату"):
            pick = st.selectbox("Дата отчёта", [r["report_date"] for r in selected][::-1])
            st.dataframe(qdf[qdf["Дата отчёта"] == pick].drop(columns="Дата отчёта"),
                         use_container_width=True, hide_index=True)

# --- Аномалии --------------------------------------------------------------
with tab_alerts:
    findings = pd.DataFrame(state.read_findings(start, end + timedelta(days=1)))
    if findings.empty:
        st.success("За выбранный период сигналов нет.")
    else:
        only_new = st.checkbox("Только новые (о них отправлялись уведомления)", value=True)
        view = findings[findings["is_new"] == 1] if only_new else findings
        view = view.assign(kind=view["kind"].map({"data": "данные", "business": "бизнес"}),
                           is_new=view["is_new"].map({1: "да", 0: "продолжение"}))
        view = view.rename(columns={"report_date": "Дата отчёта", "key": "Ключ", "kind": "Тип",
                                    "title": "Сигнал", "message": "Описание", "is_new": "Новый"})
        st.metric("Сигналов", len(view))
        st.dataframe(view, use_container_width=True, hide_index=True)

# --- Факторный анализ ------------------------------------------------------
with tab_factors:
    with_factors = [r for r in selected if r.get("factor_analysis")]
    if not with_factors:
        st.info("Для выбранного периода факторный анализ недоступен "
                "(данные недели не прошли проверки или нет предыдущей недели).")
    else:
        pick = st.selectbox("Дата отчёта", [r["report_date"] for r in with_factors][::-1], key="factor_date")
        analysis = next(r for r in with_factors if r["report_date"] == pick)["factor_analysis"]
        fig = plot_waterfall(analysis)
        st.pyplot(fig)
        plt.close(fig)
        st.caption(f"Выручка: {analysis['previous_revenue']:,.0f} → {analysis['current_revenue']:,.0f} ₽ "
                   f"({analysis['change']:+,.0f} ₽)".replace(",", " "))

# --- Запуски ---------------------------------------------------------------
with tab_runs:
    runs = pd.DataFrame(state.read_runs(50))
    if runs.empty:
        st.info("Запусков пока нет.")
    else:
        st.dataframe(runs.rename(columns={
            "id": "№", "mode": "Режим", "report_date": "Дата отчёта", "started_at": "Начало",
            "finished_at": "Конец", "status": "Статус", "error": "Ошибка"}),
            use_container_width=True, hide_index=True)