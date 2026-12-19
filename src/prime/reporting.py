"""Текст отчёта и алёртов. Короткий, чтобы читался с телефона."""

from datetime import date, timedelta

FACTOR_NAMES = {
    "subscriptions": "активные подписки",
    "payments_per_subscription": "платежей на подписку",
    "average_payment": "средний платёж",
}


def _rub(x):
    return "—" if x is None else f"{float(x):,.0f} ₽".replace(",", " ")


def _pct(x):
    return "—" if x is None else f"{float(x) * 100:.1f}%"


def _delta(cur, prev):
    if cur is None or not prev:
        return ""
    return f" ({(float(cur) / float(prev) - 1) * 100:+.1f}%)"


def _failed_checks(report):
    lines = []
    for label, key in (("день", "day"), ("неделя", "week"), ("пред. неделя", "previous_week")):
        for check in report[key]["checks"]:
            if not check["ok"]:
                lines.append(f"• {label}: {check['detail']}")
    return lines


def format_report(report, findings):
    report_date = date.fromisoformat(report["report_date"])
    day, week, prev = report["day"], report["week"], report["previous_week"]
    lines = [f"📊 ПРАЙМ — итоги {report_date - timedelta(days=1):%d.%m.%Y}"]

    if day["quality_ok"] and day["metrics"]:
        m = day["metrics"]
        lines += [
            f"Выручка: {_rub(m['revenue'])}",
            f"Платежей: {m['successful_payments']}, средний {_rub(m['average_payment'])}",
            f"Неуспешных платежей: {_pct(m['failed_payment_rate'])}",
            f"Новых подписок: {m['new_subscriptions']}, завершилось: {m['ended_subscriptions']}",
            f"Активных подписок: {m['active_subscriptions']}",
        ]
    else:
        lines.append("⚠️ Данные за день не прошли проверку качества, метрики не показаны.")

    if week["quality_ok"] and week["metrics"]:
        w = week["metrics"]
        p = prev["metrics"] if prev["quality_ok"] and prev["metrics"] else None
        lines += ["", "За 7 дней:",
                  f"Выручка: {_rub(w['revenue'])}{_delta(w['revenue'], p and p['revenue'])}",
                  f"Отток: {_pct(w['churn_rate'])}"]
    else:
        lines += ["", "⚠️ Недельные метрики недоступны: данные за неделю не прошли проверки."]

    factors = report.get("factor_analysis")
    if factors:
        lines += ["", f"Выручка недели {factors['change']:+,.0f} ₽ к предыдущей:".replace(",", " ")]
        for key, value in factors["effects"].items():
            lines.append(f"  {FACTOR_NAMES[key]}: {value:+,.0f} ₽".replace(",", " "))

    ext = report.get("external") or {}
    if ext.get("available"):
        change = f" ({ext['usd_change_pct']:+.1f}% за неделю)" if "usd_change_pct" in ext else ""
        lines += ["", f"Курс USD (ЦБ, {ext['usd_date']}): {ext['usd']:.2f} ₽{change}"]
    else:
        lines += ["", "ℹ️ Внешние данные (курс ЦБ) получить не удалось."]

    failed = _failed_checks(report)
    if failed:
        lines += ["", "Проверки данных не пройдены:"] + failed[:6]
    ongoing = [f["title"] for f in findings]
    if ongoing:
        lines += ["", "Сигналы: " + "; ".join(ongoing)]
    return "\n".join(lines)


def format_alert(finding):
    icon = "⚠️" if finding["kind"] == "data" else "🚨"
    return f"{icon} {finding['title']}\n{finding['message']}"