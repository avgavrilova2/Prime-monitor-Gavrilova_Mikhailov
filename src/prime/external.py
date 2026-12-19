"""Внешний источник: курс доллара ЦБ РФ на дату отчёта. При сбое отчёт всё равно строится."""

import logging
import time
import xml.etree.ElementTree as ET
from datetime import timedelta

import requests

CBR_URL = "https://www.cbr.ru/scripts/XML_daily.asp"


def _usd_rate(on_date, attempts=3):
    params = {"date_req": on_date.strftime("%d/%m/%Y")}
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(CBR_URL, params=params, timeout=10)
            response.raise_for_status()
            root = ET.fromstring(response.content)   # кодировку берёт из XML-заголовка
            for node in root.iter("Valute"):
                if node.findtext("CharCode") == "USD":
                    value = float(node.findtext("Value").replace(",", "."))
                    return value / int(node.findtext("Nominal")), root.get("Date")
            raise ValueError("USD не найден в ответе")
        except (requests.RequestException, ET.ParseError, ValueError, AttributeError) as exc:
            logging.warning("ЦБ РФ %s, попытка %d/%d: %s", on_date, attempt, attempts, type(exc).__name__)
            if attempt < attempts:
                time.sleep(1)
    return None


def fetch_external(report_date):
    """Курс на последний известный день (D-1) и неделей раньше (D-8): без заглядывания вперёд."""
    now = _usd_rate(report_date - timedelta(days=1))
    before = _usd_rate(report_date - timedelta(days=8))
    if now is None:
        logging.error("Внешние данные (ЦБ РФ) за %s недоступны", report_date)
        return {"available": False}
    result = {"available": True, "usd": now[0], "usd_date": now[1]}
    if before:
        result["usd_change_pct"] = (now[0] / before[0] - 1) * 100
    logging.info("ЦБ РФ: USD %.2f на %s", now[0], now[1])
    return result