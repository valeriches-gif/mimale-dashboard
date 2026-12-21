"""Заказы Mimale Baby по данным воронки, отдельно от финансовых операций."""
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal


def _sum(values):
    numbers = list(values)
    if not numbers or None in numbers:
        return None
    result = sum(Decimal(str(n)) for n in numbers)
    return int(result) if result == int(result) else float(result)


def _stocks(api):
    if api.market == "WB":
        for item in api.read("wb_stock"):
            s = item["stocks"]
            yield str(item["nmId"]), _sum([s.get("wb"), s.get("mp")])
    else:
        for item in api.read("ozon_catalog"):
            for sku in item["skus"]:
                # Не размножаем общий остаток карточки по нескольким SKU.
                levels = [s.get("present") for s in item.get("stocks") or []
                          if str(s.get("sku")) == sku or
                          (not s.get("sku") and len(item["skus"]) == 1)]
                yield sku, _sum(levels)


def build(api):
    """Месяцы, два итога и сопоставимое начало ноября. Незакрытые суммы не выдаём за итог."""
    wb = api.market == "WB"
    stock = dict(_stocks(api))
    loaded, daily = set(), defaultdict(list)
    if not wb:
        loaded = {d["date"] for d in api.read("ozon_coverage") if d["orders_loaded"]}
        for row in api.read("ozon_orders"):
            daily[row["date"]].append((str(row["sku"]), row.get("ordered_units"),
                                       row.get("ordered_amount"), None))

    def period(month, comparison=False):
        first = date(2026, month, 1)
        last = first.replace(day=18 if comparison or month == 12 else monthrange(2026, month)[1])
        days = (last - first).days + 1
        rows = []
        if wb:
            name = ("wb_compare_" if comparison else "wb_funnel_") + first.strftime("%Y%m")
            for row in api.read(name):
                p = row["requestedPeriod"]
                if (p["start"], p["end"]) != (str(first), str(last)):
                    return first, last, [], False
                s = row["selected"]
                rows.append((str(row["product"]["nmId"]), s.get("orderCount"),
                             s.get("orderSum"), row.get("currency")))
            complete = bool(rows)
        else:
            keys = [str(first + timedelta(days=i)) for i in range(days)]
            rows = [r for day in keys for r in daily[day]]
            complete = all(day in loaded for day in keys) and bool(rows)
        return first, last, rows, complete

    periods = [period(m) for m in range(5, 13)]
    summaries, products = [], []

    def add(key, slices):
        rows = [r for _, _, group, _ in slices for r in group]
        missing = [str(start)[:7] for start, _, _, good in slices if not good]
        quantities = defaultdict(list)
        amounts = defaultdict(list)
        reported = defaultdict(set)
        for first, _, group, _ in slices:
            for sku, *_ in group:
                reported[sku].add(first)
        currencies = {r[3] for r in rows}
        currency = next(iter(currencies)) if len(currencies) == 1 else None
        for sku, qty, amount, _ in rows:
            quantities[sku].append(qty)
            amounts[sku].append(amount)
        meta = dict(period=key, start=str(slices[0][0]), end=str(slices[-1][1]),
                    currency=currency, coverage_complete=not missing)
        def metrics(units, money, partial=bool(missing)):
            qty = _sum(units)
            value = _sum(money) if currency or not wb else None
            return dict(ordered_units=None if partial else qty,
                        ordered_amount=None if partial else value,
                        observed_units=qty, observed_amount=value)
        summaries.append(dict(**meta, incomplete_months=missing, observed_skus=len(quantities),
                              **metrics((r[1] for r in rows), (r[2] for r in rows))))
        ranked = sorted(quantities, key=lambda x: (-(_sum(quantities[x]) or 0), x))
        for rank, sku in enumerate(ranked, start=1):
            complete = not missing and len(reported[sku]) == len(slices)
            result = metrics(quantities[sku], amounts[sku], not complete)
            row = dict(**meta, sku=sku, **result,
                       observed_rank=rank if result["observed_units"] is not None else None)
            row["coverage_complete"] = complete
            if key == "2026-12":
                qty, left = result["ordered_units"], stock.get(sku)
                row.update(stock_snapshot=left, check_stock=None if qty is None or left is None
                           else qty > 0 and left <= 0)
            products.append(row)

    for window in periods:
        add(str(window[0])[:7], [window])
    add("november_1_18", [period(11, comparison=True)])
    add("may_november", periods[:-1])
    add("may_december_18", periods)
    api.save("summary", summaries)
    api.save("by_sku", products)
