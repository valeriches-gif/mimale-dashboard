"""Refresh both seller APIs in an isolated folder and return a reconciled window."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import Event
from typing import Callable

import ozon_read
import wb_read
from access import MSK, START, Reader, SafeError, check_wb, reason
from . import ledger
from .ledger import require


class _DailyReader(Reader):
    """Unlike manual exports, an unattended refresh must stop on any failed page."""

    def run(self, label, fn):
        self.note(label)
        try:
            fn()
        except Exception as exc:
            raise SafeError(f"{label}. {reason(exc)}") from None
        return True


def _check_wb(src, first, last):
    stocks = set()
    for r in src.read("wb_stock"):
        nm = int(r["nmId"])
        require(nm > 0 and nm not in stocks and ledger.brand(r["brandName"]),
                "Неверная карточка в остатках WB")
        require(all(type(r["stocks"].get(k)) is int for k in ("wb", "mp")),
                "Не удалось получить остатки WB и продавца")
        stocks.add(nm)
    require(stocks, "WB не вернул текущие остатки")
    for left, right in wb_read._months(first, last):
        expected = dict(start=str(left), end=str(right))
        ids = set()
        for r in src.read(f"wb_funnel_{left:%Y%m}"):
            nm = int(r["product"]["nmId"])
            require(nm not in ids and nm in stocks and ledger.brand(r["product"]["brandName"]),
                    "Не совпали карточки воронки и остатков WB")
            require(r["requestedPeriod"] == expected and r["selected"].get("period", expected)
                    == expected and r["currency"] == "RUB", "Неверный период или валюта воронки WB")
            ids.add(nm)
        require(ids, "Не загружена воронка WB")


def _check_ozon(src, first, last):
    skus = set()
    for card in src.read("ozon_catalog"):
        skus.update(card["skus"])
        require(isinstance(card["stocks"], list) and all(
            s.get("source") and type(s.get("present")) is int for s in card["stocks"]),
            "Не получены остатки Ozon")
    coverage = list(src.read("ozon_order_coverage"))
    require(len(coverage) == (last - first).days + 1 and all(
        row["orders_loaded"] is True and row["date"] == str(first + timedelta(days=i))
        for i, row in enumerate(coverage)), "Пробел в выгрузке заказов Ozon")
    pairs = set()
    for r in src.read("ozon_orders"):
        key = r["date"], r["sku"]
        require(key not in pairs and r["sku"] in skus and str(first) <= r["date"] <= str(last),
                "Дублирование или неверный период заказов Ozon")
        units = ledger.money(r["ordered_units"])
        require(units == int(units) and units >= 0 and ledger.money(r["ordered_amount"]) >= 0,
                "Неверная сумма или количество заказов Ozon")
        pairs.add(key)


def _load(api, start, end):
    first = start.replace(day=1)
    if api.market == "WB":
        wb_read.collect(api, start, end, funnel_start=first)
    else:
        ozon_read.collect(api, start, end, orders_start=first)
    api.report("finished")
    src = ledger.read_export(api.folder / "status.json", api.market, start, end)
    (_check_wb if api.market == "WB" else _check_ozon)(src, first, end)
    return src


def collect(root: Path, start: date, end: date, wb_token: str, client_id: str,
            ozon_key: str, log: Callable[[str], None]) -> tuple[dict, Path, Path]:
    """Collect finance from Monday and WB funnel / Ozon orders from the month's start.

    The caller owns the temporary root and must remove it after building the report.
    No credentials are persisted. This entry point is for the seller's own machine.
    """
    if not START <= start <= end < datetime.now(MSK).date() or (start != START and start.weekday()):
        raise SafeError("Начните с понедельника. Последний доступный день — вчера по Москве.")
    if not client_id or not ozon_key:
        raise SafeError("Укажите Client ID и ключ Ozon.")
    mask = check_wb(wb_token)
    if not all(mask & (1 << bit) for bit in (13, 2)):
        raise SafeError("Для WB нужны категории «Финансы» и «Аналитика».")
    stop = Event()
    data = Path(root) / "data"
    wb = _DailyReader("WB", wb_token, "", log, stop, data, start=start, end=end)
    oz = _DailyReader("Ozon", ozon_key, client_id, log, stop, data, start=start, end=end)
    try:
        for api in (wb, oz):
            api.run(f"{api.market}. Проверка доступа", api.verify)
            api.folder.mkdir(parents=True, exist_ok=False)
        sources = {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(_load, api, start, end) for api in (wb, oz)]
            try:
                for task in as_completed(tasks):
                    src = task.result()
                    sources[src.meta["market"]] = src
            finally:
                stop.set()
        return ledger.combine(sources["WB"], sources["Ozon"], []), wb.folder, oz.folder
    finally:
        wb.headers.clear()
        oz.headers.clear()
