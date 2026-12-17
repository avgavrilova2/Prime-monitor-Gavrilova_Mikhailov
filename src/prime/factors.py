from math import isclose

import matplotlib.pyplot as plt


def calculate_factors(previous, current):
    """Цепные подстановки: подписки × платежи на подписку × средний платёж."""
    if not previous["quality_ok"] or not current["quality_ok"]:
        return None
    old = previous["metrics"]
    new = current["metrics"]
    a0, a1 = old["active_subscriptions"], new["active_subscriptions"]
    b0, b1 = old["payments_per_subscription"], new["payments_per_subscription"]
    c0, c1 = old["average_payment"], new["average_payment"]
    if None in (b0, b1, c0, c1):
        return None
    effects = {
        "subscriptions": (a1 - a0) * b0 * c0,
        "payments_per_subscription": a1 * (b1 - b0) * c0,
        "average_payment": a1 * b1 * (c1 - c0),
    }
    change = new["revenue"] - old["revenue"]
    if not isclose(sum(effects.values()), change, rel_tol=1e-9, abs_tol=0.01):
        raise ValueError("Не сошёлся факторный анализ")
    return {"previous_revenue": old["revenue"], "current_revenue": new["revenue"],
            "change": change, "effects": effects}


def plot_waterfall(factors):
    if factors is None:
        return None
    labels = ["Активные\nподписки", "Платежей\nна подписку", "Средний\nплатёж", "Итого"]
    values = list(factors["effects"].values())
    fig, ax = plt.subplots(figsize=(8, 4))
    level = 0
    for i, value in enumerate(values):
        next_level = level + value
        ax.bar(i, abs(value), bottom=min(level, next_level),
               color="seagreen" if value >= 0 else "indianred")
        ax.plot([i + 0.4, i + 0.6], [next_level, next_level], color="gray", linewidth=0.8)
        ax.annotate(f"{value:+,.0f}", (i, next_level), xytext=(0, 5 if value >= 0 else -12),
                    textcoords="offset points", ha="center")
        level = next_level
    total = factors["change"]
    ax.bar(3, abs(total), bottom=min(0, total), color="steelblue")
    ax.annotate(f"{total:+,.0f}", (3, total), xytext=(0, 5 if total >= 0 else -12),
                textcoords="offset points", ha="center")
    ax.axhline(0, color="gray", linewidth=0.8)
    ax.set_xticks(range(4), labels)
    ax.set_ylabel("Изменение выручки, руб.")
    ax.set_title("Изменение выручки: последние 7 дней к предыдущим")
    ax.ticklabel_format(axis="y", style="plain")
    ax.margins(y=0.2)
    fig.tight_layout()
    return fig
