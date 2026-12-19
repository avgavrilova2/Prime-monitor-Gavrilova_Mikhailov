"""Командная строка: prime report | replay | backfill."""

import argparse
import logging
import os
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")   # без окна: нужно для cron/launchd

import matplotlib.pyplot as plt  # noqa: E402

from prime import settings, state, telegram  # noqa: E402
from prime.analytics import build_report  # noqa: E402
from prime.anomalies import split_new  # noqa: E402
from prime.config import get_engine  # noqa: E402
from prime.external import fetch_external  # noqa: E402
from prime.factors import plot_waterfall  # noqa: E402
from prime.logs import setup_logging  # noqa: E402
from prime.reporting import format_alert, format_report  # noqa: E402
from prime.storage import save_report  # noqa: E402


def process_day(engine, day, *, send, mark_processed, out=None, show=True, resend=False):
    logging.info("Старт обработки даты отчёта %s (отправка в Telegram: %s)", day, send)
    report = build_report(engine, day, path=settings.DB_PATH)
    report["external"] = fetch_external(day)
    save_report(day, report, settings.DB_PATH)

    findings, new = split_new(engine, day, settings.DB_PATH)
    new_keys = {f["key"] for f in new}
    queue = []
    if send:
        # новый по данным, либо о нём ещё ни разу не ставили алёрт
        queue = [(f["key"], format_alert(f)) for f in findings
                 if f["key"] in new_keys or not state.recently_alerted(f["key"], day, 30)]
    state.commit_day(day, findings, new_keys, queue, mark_processed=False)
    logging.info("Дата %s: сигналов %d, новых %d (%s)", day, len(findings), len(new),
                 ", ".join(sorted(new_keys)) or "нет")

    text = format_report(report, findings)
    figure = plot_waterfall(report["factor_analysis"]) if (send or out) else None
    try:
        if send:
            if state.report_sent(day) and not resend:
                logging.info("Отчёт за %s уже отправлялся в Telegram, повторно не отправляем (--resend)", day)
            else:
                if not telegram.send_message(text):
                    raise RuntimeError("Telegram не принял отчёт")
                state.mark_report_sent(day)
            if figure is not None and (resend or not state.photo_sent(day)):
                if not telegram.send_photo(figure, "Изменение выручки: 7 дней к предыдущим 7"):
                    raise RuntimeError("Telegram не принял диаграмму")
                state.mark_photo_sent(day)
            for alert in state.unsent_alerts(day):
                if telegram.send_message(alert["text"]):
                    state.mark_sent(alert["id"])
                    logging.info("Алёрт отправлен: %s", alert["text"].splitlines()[0])
            if state.unsent_alerts(day):
                raise RuntimeError("Не все алёрты отправлены в Telegram")
        if out:
            out_dir = Path(out)
            out_dir.mkdir(parents=True, exist_ok=True)
            body = text + "".join("\n\n" + format_alert(f) for f in new)
            (out_dir / f"report_{day}.txt").write_text(body, encoding="utf-8")
            if figure is not None:
                figure.savefig(out_dir / f"waterfall_{day}.png", dpi=130)
        if show and not send:
            print(text)
            for finding in new:
                print("\n" + format_alert(finding))
        if mark_processed:
            state.mark_processed(day)   # последним: до этого место падению день не засчитывается
    finally:
        if figure is not None:
            plt.close(figure)
    return findings, new


def _run(mode, day, action, notify):
    run_id = state.start_run(mode, day)
    try:
        action(get_engine())
    except Exception as exc:
        logging.exception("Запуск %s за %s упал", mode, day)
        state.finish_run(run_id, "failed", type(exc).__name__)
        if notify:
            telegram.send_message(f"❌ Запуск {mode} за {day} упал: {type(exc).__name__}")
        return 1
    state.finish_run(run_id, "ok")
    return 0


def cmd_report(args):
    day = date.fromisoformat(args.date)
    return _run("report", day, lambda engine: process_day(
        engine, day, send=not args.no_telegram, mark_processed=False, out=args.out,
        resend=args.resend),
        notify=not args.no_telegram)


def cmd_replay(args):
    last = state.last_processed()
    day = last + timedelta(days=1) if last else settings.REPLAY_START
    if day > settings.LAST_DAY:
        logging.info("История закончилась (последняя дата отчёта %s) — обрабатывать нечего",
                     settings.LAST_DAY)
        return 0
    return _run("replay", day, lambda engine: process_day(
        engine, day, send=not args.no_telegram, mark_processed=True, out=args.out),
        notify=not args.no_telegram)


def cmd_backfill(args):
    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    if start > end:
        raise SystemExit("--start должен быть не позже --end")
    stats, failed = Counter(), 0
    run_id = state.start_run("backfill", start)
    try:
        engine = get_engine()
    except Exception as exc:
        logging.exception("Backfill: не удалось настроить подключение к базе")
        state.finish_run(run_id, "failed", type(exc).__name__)
        return 1
    day = start
    while day <= end:
        try:
            _, new = process_day(engine, day, send=False, mark_processed=False,
                                 out=args.out, show=False)
            stats.update(f["key"] for f in new)
        except Exception:
            failed += 1
            logging.exception("Backfill: дата %s не обработана", day)
        day += timedelta(days=1)
    state.finish_run(run_id, "failed" if failed else "ok", f"{failed} дат с ошибкой" if failed else None)
    summary = ", ".join(f"{k}: {v}" for k, v in sorted(stats.items())) or "новых сигналов нет"
    logging.info("Backfill %s — %s завершён. Новые сигналы: %s", start, end, summary)
    print(f"Backfill {start} — {end}. Новые сигналы: {summary}. Ошибок: {failed}")
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="prime", description="Мониторинг подписки ПРАЙМ")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("report", help="полный отчёт за дату")
    p.add_argument("--date", required=True, help="дата отчёта YYYY-MM-DD")
    p.add_argument("--no-telegram", action="store_true", help="не отправлять, вывести в консоль")
    p.add_argument("--out", help="папка для сохранения текста и графика")
    p.add_argument("--resend", action="store_true", help="отправить отчёт повторно, даже если он уже отправлялся")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("replay", help="обработать следующий день истории")
    p.add_argument("--no-telegram", action="store_true")
    p.add_argument("--out")
    p.set_defaults(func=cmd_replay)

    p = sub.add_parser("backfill", help="пересчитать период без Telegram")
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True, help="включительно")
    p.add_argument("--out")
    p.set_defaults(func=cmd_backfill)

    args = parser.parse_args(argv)
    setup_logging()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()