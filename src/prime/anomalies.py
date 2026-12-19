"""Правила: сначала проблемы с данными, потом бизнес-аномалии."""

import logging
from datetime import timedelta
from statistics import median

from prime import settings
from prime.analytics import get_period

_memo = {}   # результат правил по дате, чтобы не пересчитывать в backfill


def _num(x):
    return f"{x:,.0f}".replace(",", " ")


def _baseline(engine, day, path, getter):
    """Значения показателя в тот же день недели за последние N недель."""
    values = []
    for k in range(1, settings.BASELINE_WEEKS + 1):
        d = day - timedelta(days=7 * k)
        p = get_period(engine, d, d + timedelta(days=1), path)
        value = getter(p["metrics"]) if p["quality_ok"] and p["metrics"] else None
        if value is not None:
            values.append(float(value))
    return values


def _deviation(engine, day, path, getter, x, floor):
    """(обычное значение, отклонение в робастных сигмах) или None, если истории мало.

    Сигма = 1.4826 * MAD. Нижняя граница floor * медиана не даёт «сигме»
    схлопнуться в ноль, когда показатель почти не колеблется.
    """
    base = _baseline(engine, day, path, getter)
    if len(base) < settings.MIN_BASELINE_POINTS:
        logging.info("Мало истории для базовой линии (%d точек) — правило пропущено", len(base))
        return None
    med = median(base)
    mad = median(abs(v - med) for v in base)
    scale = max(1.4826 * mad, floor * abs(med), 1e-9)
    return med, (x - med) / scale


def _data_findings(periods):
    merged = {}
    for label, p in periods:
        if not p["available"]:
            continue
        for check in p["checks"]:
            if not check["ok"]:
                item = merged.setdefault(check["name"], {"labels": [], "detail": check["detail"]})
                item["labels"].append(label)
    return [{
        "key": f"data:{name}", "kind": "data", "title": "Проблема с данными",
        "message": (f"Проверка «{name}» не пройдена ({', '.join(item['labels'])}): {item['detail']}. "
                    "Метрики этих периодов не рассчитаны, это не падение бизнеса. "
                    "Проверьте выгрузку данных."),
    } for name, item in merged.items()]


def _rule_cancellations(engine, day_date, day, path):
    x = day["metrics"]["ended_subscriptions"]
    dev = _deviation(engine, day_date, path, lambda m: m["ended_subscriptions"], x, 0.1)
    if dev is None:
        return None
    med, z = dev
    if z < settings.Z_THRESHOLD or x < settings.CANCEL_MIN_RATIO * med:
        return None
    channels = day["cancellations_by_channel"]
    top = channels[0] if channels else None
    where = (f" Основной канал: {top['channel']} — {top['ended_subscriptions'] / x:.0%} отмен."
             if top and x else "")
    ratio = f" (в {x / med:.1f} раза)" if med > 0 else ""
    return {
        "key": "cancellations_spike", "kind": "business", "title": "Всплеск отмен подписок",
        "message": (f"За {day_date:%d.%m.%Y} отменено {x} подписок при обычных ≈{med:.0f}"
                    f"{ratio}.{where} Проверьте условия партнёра или канала, "
                    "изменения тарифов и платёжные сбои."),
    }


def _rule_revenue_drop(engine, day_date, day, path):
    x = float(day["metrics"]["revenue"])
    dev = _deviation(engine, day_date, path, lambda m: m["revenue"], x, 0.03)
    if dev is None:
        return None
    med, z = dev
    if z > -settings.Z_THRESHOLD or x > med * (1 - settings.REVENUE_MIN_DROP):
        return None
    return {
        "key": "revenue_drop", "kind": "business", "title": "Падение выручки",
        "message": (f"Выручка за {day_date:%d.%m.%Y}: {_num(x)} ₽ при обычных ≈{_num(med)} ₽ "
                    f"({x / med - 1:+.0%}). Данные за день прошли проверки. "
                    "Смотрите факторный анализ: активные подписки, платежи на подписку, средний платёж."),
    }


def _rule_failed_rate(engine, day_date, day, path):
    x = day["metrics"]["failed_payment_rate"]
    if x is None:
        return None
    dev = _deviation(engine, day_date, path, lambda m: m["failed_payment_rate"], x, 0.1)
    if dev is None:
        return None
    med, z = dev
    if z < settings.Z_THRESHOLD or x - med < settings.FAILED_MIN_ABS:
        return None
    return {
        "key": "failed_payments_rise", "kind": "business", "title": "Рост неуспешных платежей",
        "message": (f"Доля неуспешных платежей за {day_date:%d.%m.%Y}: {x:.1%} при обычных ≈{med:.1%}. "
                    "Проверьте платёжного провайдера и причины отказов."),
    }

def _check_payment_volume(engine, day_date, day, path):
    """Недогрузка платежей: платежей на активную подписку заметно меньше обычного."""
    x = day["metrics"]["payments_per_subscription"]
    if x is None:
        return None
    dev = _deviation(engine, day_date, path, lambda m: m["payments_per_subscription"], x, 0.03)
    if dev is None:
        return None
    med, z = dev
    if z > -settings.Z_THRESHOLD or x > med * (1 - settings.VOLUME_MIN_DROP):
        return None
    return {
        "key": "data:payment_volume", "kind": "data", "title": "Проблема с данными",
        "message": (f"Платежей на 1000 подписок за {day_date:%d.%m.%Y}: {x * 1000:.1f} при обычных "
                    f"≈{med * 1000:.1f} ({x / med - 1:+.0%}). Это больше, чем объясняется изменением "
                    "базы подписок: похоже на неполную выгрузку платежей. Выручка и доля неуспешных "
                    "платежей за день недостоверны, сигналы по ним не формируются. "
                    "Проверьте загрузку платежей."),
    }

RULES = [_rule_cancellations, _rule_revenue_drop, _rule_failed_rate]
PAYMENT_RULES = {_rule_revenue_drop, _rule_failed_rate}

def evaluate(engine, report_date, path):
    """Все сигналы за дату отчёта. Бизнес-правила — только если данные дня достоверны."""
    if report_date in _memo:
        return _memo[report_date]
    one = timedelta(days=1)
    day = get_period(engine, report_date - one, report_date, path)
    week = get_period(engine, report_date - 7 * one, report_date, path)
    previous = get_period(engine, report_date - 14 * one, report_date - 7 * one, path)
    findings = _data_findings([("день", day), ("неделя", week), ("пред. неделя", previous)])
    if day["quality_ok"] and day["metrics"]:
        volume = _check_payment_volume(engine, report_date - one, day, path)
        if volume:
            findings.append(volume)
        for rule in RULES:
            if volume and rule in PAYMENT_RULES:
                continue
            finding = rule(engine, report_date - one, day, path)
            if finding:
                findings.append(finding)
    _memo[report_date] = findings
    return findings


def split_new(engine, report_date, path):
    """(все сигналы, только новые). Новый — если ключа не было в предыдущие N дней."""
    today = evaluate(engine, report_date, path)
    seen = set()
    for i in range(1, settings.REPEAT_WINDOW_DAYS + 1):
        seen |= {f["key"] for f in evaluate(engine, report_date - timedelta(days=i), path)}
    return today, [f for f in today if f["key"] not in seen]