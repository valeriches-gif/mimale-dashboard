"""Reconcile local seller exports by financial date. No credentials or network.

Each row contains date, market, SKU (empty for shared costs), sold, returned,
seller turnover after returns, logistics, ads, operating income before COGS,
penalties, storage and acquiring. Expenses are positive and already deducted
from operating income. Never subtract them again.
"""
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

START = "2026-05-01"
ZERO = D(0)


class InvalidExport(ValueError):
    """A validation failure that can be shown without revealing raw data."""


def require(ok, message):
    if not ok:
        raise InvalidExport(message)


def brand(value):
    return re.sub(r"[\W_]+", "", str(value).casefold()) == "mimalebaby"


def money(raw):
    v = D(raw)
    require(v.is_finite(), "Неверная сумма в отчёте")
    return v


def rub(data):
    require(data["currency"] == "RUB", "Начисление в другой валюте")
    return money(data["amount"])


@dataclass
class Amounts:
    sold: int = 0
    returned: int = 0
    turnover: D = ZERO
    logistics: D = ZERO
    ads: D = ZERO
    operating: D = ZERO
    penalties: D = ZERO
    storage: D = ZERO
    acquiring: D = ZERO

    def values(self):
        return [self.sold, self.returned, float(self.turnover), float(self.logistics),
                float(self.ads), float(self.operating), float(self.penalties),
                float(self.storage), float(self.acquiring)]


@dataclass
class Source:
    folder: Path
    meta: dict
    dates: set
    amounts: dict = field(default_factory=lambda: defaultdict(Amounts))
    credit: dict = field(default_factory=lambda: defaultdict(lambda: [ZERO, ZERO]))
    preliminary: set = field(default_factory=set)
    mixed: list = field(default_factory=list)

    def read(self, name):
        require(name in self.meta["rows"], f"Файл {name} не отмечен как выгруженный")
        n = 0
        with (self.folder / (name + ".jsonl")).open(encoding="utf-8-sig") as file:
            for n, line in enumerate(file, 1):
                yield json.loads(line, parse_float=D)
        require(n == self.meta["rows"][name], f"Не совпало число строк в {name}")


def wb_record(src, r, common, day):
    sku = "" if common else str(r["nmId"])
    if common:
        require(not r.get("brandName") and not r.get("vendorCode")
                and r.get("nmId") in (None, 0, "0", ""), "Товар в общих строках WB")
    else:
        require(brand(r["brandName"]) and int(sku) > 0, "Проверьте бренд и артикул WB")
    a = src.amounts[day, sku]
    signs = {"Продажа": 1, "Возврат": -1, "": 0}
    sign = signs[r["docTypeName"]]
    op = r["sellerOperName"]
    if op in ("Продажа", "Возврат"):
        require(not common and signs[op] == sign and type(r["quantity"]) is int and r["quantity"] > 0,
                "Некорректный тип продажи WB")
        qty = r["quantity"]
        if sign == 1:
            a.sold += qty
        else:
            a.returned += qty
        a.turnover += sign * qty * money(r["retailPriceWithDisc"])
    else:
        require(money(r["retailAmount"]) == 0, "Неизвестная операция продажи WB")
    fee = money(r["deduction"])
    if common:
        reason = r.get("bonusTypeName") or ""
        if "WB Продвижение" in reason:
            a.ads += fee
        elif "основного долга" in reason or "оплаты процентов" in reason:
            src.credit[day][0 if "основного долга" in reason else 1] += fee
            fee = ZERO
    delivery = money(r["deliveryService"])
    penalty = money(r["penalty"])
    storage = money(r["paidStorage"])
    a.logistics += delivery
    a.penalties += penalty
    a.storage += storage
    a.acquiring += sign * money(r["acquiringFee"])
    # WB already includes acquiring in forPay. Corrections can have zero units.
    a.operating += (
        sign * (money(r["forPay"]) - money(r["cashbackAmount"])
                - money(r["cashbackCommissionChange"]))
        - delivery - penalty - storage - fee - money(r["paidAcceptance"])
        - money(r["additionalPayment"]) - money(r["paymentSchedule"])
    )


def load_wb(src):
    require(not any("Финансовая детализация" in e for e in src.meta["errors"]),
            "WB вернул ошибку финансовой детализации")
    require(not any("пропустил товарные строки" in w for w in src.meta["warnings"]),
            "WB пропустил часть товарных строк")
    weekly, seen = set(), set()
    months = sorted({d[:7].replace("-", "") for d in src.dates})
    for daily in (False, True):
        names = ("daily", "daily_unallocated") if daily else ("finance", "unallocated")
        for month in months:
            files = [f"wb_{kind}_{month}" for kind in names]
            if daily and not any(name in src.meta["rows"] for name in files):
                continue
            for name, common in zip(files, (False, True)):
                for r in src.read(name):
                    day = r["rrDate"][:10]
                    require(day in src.dates and day[:7].replace("-", "") == month
                            and r["dateFrom"][:10] <= day <= r["dateTo"][:10],
                            "Дата WB за пределами отчёта")
                    require(r["currency"] == "RUB", "Отчёт WB в другой валюте")
                    key = (str(r["reportId"]), str(r["rrdId"]))
                    require(key not in seen, "Повтор строки WB")
                    seen.add(key)
                    (src.preliminary if daily else weekly).add(day)
                    wb_record(src, r, common, day)
    if src.preliminary and weekly:
        require(max(weekly) < min(src.preliminary), "Пересечение недельных и дневных отчётов WB")
    # WB exports do not include a separate coverage manifest. Do not silently
    # turn a day with no financial evidence into a zero-sales day.
    missing = src.dates - weekly - src.preliminary
    if missing:
        raise InvalidExport(f"Нет подтверждения финансов WB за {min(missing)}")


def ozon_item(src, day, p, catalog, is_fee):
    sku = str(p["sku"])
    require(sku in catalog, "SKU отсутствует в каталоге Ozon")
    a = src.amounts[day, sku]
    delta = ZERO
    if is_fee:
        for fee in p["fees"]:
            v = rub(fee["accrued"])
            if fee["type_id"] == 1:
                a.acquiring -= v
            if fee["type_id"] == 46:
                a.storage -= v
            delta += v
    else:
        c = p["commission"]
        if c:
            seller = rub(c["seller_price"])
            require(p["quantity"] == 1 and seller * rub(c["sale_price"]) > 0,
                    "Проверьте количество и знак цены Ozon")
            if seller > 0:
                a.sold += 1
            else:
                a.returned += 1
            a.turnover += seller
            delta += sum(rub(c[k]) for k in ("sale_price", "coinvestment", "bonus", "commission"))
        delivery = sum((rub(f["accrued"]) for f in p["services"]), ZERO)
        require(delivery == (rub(p["delivery_total"]) if p["delivery_total"] else ZERO),
                "Не сходится детализация логистики Ozon")
        a.logistics -= delivery
        delta += delivery
    a.operating += delta
    return delta


def load_ozon(src):
    # A partial run can contain complete finances and unavailable reviews or orders.
    require(not any(e.startswith(("Ozon finance", "Ozon, каталог", "Ozon, SKU"))
                    for e in src.meta["errors"]), "Неполная загрузка финансов или каталога Ozon")
    days = set()
    for r in src.read("ozon_coverage"):
        require(r["date"] not in days and r["finance_loaded"] is True,
                "Дублирование или пробел в финансовом покрытии Ozon")
        days.add(r["date"])
    require(days == src.dates, "Даты Ozon не совпали с периодом выгрузки")
    catalog = set()
    for r in src.read("ozon_catalog"):
        require(brand(r["brand"]) or r.get("confirmed_by_owner"), "Проверьте бренд Ozon")
        require(r["skus"], "Карточка Ozon без идентификатора SKU")
        for s in r["skus"]:
            require(int(s) > 0 and str(s) not in catalog, "Повтор или пустой SKU Ozon")
            catalog.add(str(s))
    require(catalog, "Пустой каталог Ozon")
    seen = set()
    for name in ("ozon_accruals", "ozon_unallocated"):
        for r in src.read(name):
            day, key = r["date"], str(r["accrual_id"])
            require(day in days and r["accrual_id"], "Дата или идентификатор Ozon отсутствуют")
            require(key not in seen, "Повтор начисления Ozon")
            seen.add(key)
            delta = ZERO
            if name == "ozon_unallocated":
                require(r["accrued_category"] == "NON_ITEM" and r["fees"],
                        "Неизвестный тип общих начислений Ozon")
                a = src.amounts[day, ""]
                for fee in r["fees"]:
                    v = rub(fee["accrued"])
                    if fee["type_id"] == 93:
                        a.penalties -= v
                    if fee["type_id"] == 46:
                        a.storage -= v
                    delta += v
                a.operating += delta
            else:
                require(r["products"] or r["item_fees"], "Пустое начисление Ozon")
                for p in r["products"]:
                    delta += ozon_item(src, day, p, catalog, False)
                for p in r["item_fees"]:
                    delta += ozon_item(src, day, p, catalog, True)
            if r["total_amount"] is None:
                require(r.get("mixed"), "Отсутствует контрольная сумма Ozon")
                src.mixed.append((day, delta))
            else:
                require(delta == rub(r["total_amount"]), "Не сходится начисление Ozon")


def read_export(path, market, start, end=None):
    """Validate a specific run. Daily loads must never fall back to yesterday's export."""
    meta = json.loads(path.read_text(encoding="utf-8-sig"))
    require(meta["market"] == market and brand(meta["brand"]), "Другой бренд или площадка")
    require(meta["state"] in ("finished", "partial"), "Выгрузка не завершена")
    require(meta["start"] == str(start) and meta["end"] >= str(start), "Другой период выгрузки")
    if end is not None:
        require(meta["end"] == str(end), "Другая дата окончания выгрузки")
        require(meta["state"] == "finished" and not meta["errors"], "Выгрузка не завершена")
    first = date.fromisoformat(meta["start"])
    last = date.fromisoformat(meta["end"])
    dates = {str(first + timedelta(days=i)) for i in range((last - first).days + 1)}
    src = Source(path.parent, meta, dates)
    (load_wb if market == "WB" else load_ozon)(src)
    return src


def latest(root, market, warnings):
    folders = sorted((root / "data" / market).glob("*/status.json"), reverse=True)
    for path in folders:
        try:
            return read_export(path, market, START)
        except (OSError, ValueError, TypeError, ArithmeticError, KeyError, AttributeError) as err:
            why = str(err) if isinstance(err, InvalidExport) else "Проверьте файлы и формат данных"
            warnings.append(f"{market} · {path.parent.name} пропущена. {why}")
    reasons = [w for w in warnings if w.startswith(market + " · ")]
    raise InvalidExport(f"Нет полной выгрузки {market} с {START}. " + " ".join(reasons[:2]))


def build(root: Path) -> dict:
    """Select the latest verified exports, clipped to their common end date."""
    warnings = []
    wb = latest(Path(root), "WB", warnings)
    oz = latest(Path(root), "Ozon", warnings)
    return combine(wb, oz, warnings)


def combine(wb: Source, oz: Source, warnings: list) -> dict:
    start = min(wb.dates)
    require(start == min(oz.dates), "Начало периода WB и Ozon не совпало")
    wb_end, oz_end = max(wb.dates), max(oz.dates)
    end = min(wb_end, oz_end)
    if wb_end != oz_end:
        warnings.append(f"Выгрузки заканчиваются в разные дни. Общий период ограничен {end}.")
    rows = sorted(
        [day, market, code, *amount.values()]
        for market, src in (("WB", wb), ("Ozon", oz))
        for (day, code), amount in src.amounts.items() if day <= end
    )
    preliminary = min((d for d in wb.preliminary if d <= end), default=None)
    credit = sorted([d, float(p), float(i)] for d, (p, i) in wb.credit.items() if d <= end)
    mixed = defaultdict(list)
    for d, v in oz.mixed:
        if d <= end:
            mixed[d].append(v)
    mixed_days = [[d, len(values), sum(values, ZERO)] for d, values in sorted(mixed.items())]
    extra = dict(
        wbEnd=wb_end, ozonEnd=oz_end, wbPreliminaryFrom=preliminary,
        ozonFirst=min((d for d, _ in oz.amounts if d <= end), default=None),
        wbSource=wb.folder.name, ozonSource=oz.folder.name, credit=credit,
        principal=round(sum(c[1] for c in credit), 2), interest=round(sum(c[2] for c in credit), 2),
        mixedAmount=float(sum((v for _, _, v in mixed_days), ZERO)),
        mixedCount=sum(count for _, count, _ in mixed_days),
        mixedDays=[[day, count, float(v)] for day, count, v in mixed_days], warnings=warnings,
        expenseNote="Штрафы WB включают штрафы по кабинету и по товарам. "
                    "На Ozon в эту графу входит превышение индекса ошибок, в хранение — "
                    "размещение на складах Ozon. Реклама показана по удержаниям WB.",
    )
    return dict(start=start, end=end, rows=rows, extra=extra)
