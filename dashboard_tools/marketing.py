"""Refresh optional marketing data in the encrypted dashboard, independently of sales."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
from threading import Event

import audience
from access import END, Reader, check_wb
from wb_read import _months

FLOW = {"opens": "openCount", "carts": "cartCount", "orders": "orderCount",
        "amount": "orderSum", "buyouts": "buyoutCount", "buyout_amount": "buyoutSum",
        "cancels": "cancelCount"}
ADS = {"ads": "sum", "ad_orders": "orders", "ad_amount": "sumPrice",
       "ad_views": "views", "ad_clicks": "clicks"}
KINDS = ("direct", "associated", "multicard")


def _read(path):
    with path.open(encoding="utf-8-sig") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def _sum(rows, field):
    if rows is None:
        return None
    value = sum((Decimal(str(r[field])) for r in rows), Decimal(0))
    if not value.is_finite():
        raise ValueError()
    return int(value) if value == int(value) else float(value)


def _ratio(a, b):
    return a / b if a is not None and b else None


def _ads(rows):
    stats = {key: _sum(rows, field) for key, field in ADS.items()}
    for kind in KINDS:
        subset = [r for r in rows if r["conversionType"] == kind] if rows is not None else None
        stats[f"ad_{kind}_amount"] = _sum(subset, "sumPrice")
        stats[f"ad_{kind}_orders"] = _sum(subset, "orders")
    stats.update(ad_drr=_ratio(stats["ads"], stats["ad_amount"]),
                 ad_drr_direct=_ratio(stats["ads"], stats["ad_direct_amount"]),
                 ad_ctr=_ratio(stats["ad_clicks"], stats["ad_views"]),
                 ad_cpc=_ratio(stats["ads"], stats["ad_clicks"]))
    return stats


def _metrics(flow, ads):
    r = {key: _sum(flow or None, field) for key, field in FLOW.items()}
    r.update(_ads(ads))
    closed = r["buyouts"] + r["cancels"] if flow else None
    r.update(pending=r["orders"] - closed if flow else None,
             cart_rate=_ratio(r["carts"], r["opens"]),
             order_rate=_ratio(r["orders"], r["carts"]),
             open_order_rate=_ratio(r["orders"], r["opens"]),
             buyout_rate=_ratio(r["buyouts"], closed),
             drr=_ratio(r["ads"], r["amount"]))
    return r


def _group(rows, field):
    groups = defaultdict(list)
    for row in rows:
        groups[str(row[field])].append(row)
    return groups


def _wb_month(data, path, start, end, ads):
    period = {"start": str(start), "end": str(end)}
    by_id = {}
    for r in _read(path):
        sku = str(r["product"]["nmId"])
        if (r["requestedPeriod"] != period or r["selected"].get("period", period) != period
                or r["currency"] != "RUB" or sku in by_id):
            raise ValueError()
        by_id[sku] = r["selected"]
    if not by_id:
        raise ValueError()
    if ads is not None and any(r.get("currency") != "RUB" or r.get("conversionType") not in KINDS
                               or not str(start) <= r["date"] <= str(end) for r in ads):
        raise ValueError()
    # Keep the latest complete ad report selectable even if access to ads is lost.
    full, pending = f"wb_{start:%Y%m}", f"funnel_{start:%Y%m}"
    previous = next((r for r in data["flow"] if r["period"] == full), None)
    if not ads and any(r.get("ads") for r in data["flow"]
                       if r["period"] in (full, str(start)[:7])):
        ads = None
    if ads is None and previous and previous["end"] >= str(end):
        return
    key = full if ads is not None else pending
    by_sku = _group(ads or [], "nmId")
    fresh = {"flow": [dict(period=key, **period, **_metrics(list(by_id.values()), ads))],
             "detail": [dict(period=key, sku=sku, **_metrics(
                 [by_id[sku]] if sku in by_id else None,
                 by_sku[sku] if ads is not None else None))
                 for sku in sorted(by_id.keys() | by_sku.keys())]}
    for table, field in (("campaigns", "advertId"), ("placements", "placement")):
        fresh[table] = [dict(period=key, **{field: label}, **_ads(rows))
                        for label, rows in _group(ads or [], field).items()]
    # Archived aggregate periods use the original monthly rows and stay unchanged.
    for table, rows in fresh.items():
        data[table] = [r for r in data.get(table, []) if r["period"] not in (key, pending)] + rows
    dates = data["marketingDates"]
    dates["wbFunnel"] = max(dates["wbFunnel"], str(end))
    if ads is not None:
        dates["wbAds"] = max(dates["wbAds"], str(end))


def _reviews(data, api, ids):
    previous = len(api.issues)
    audience.wb_reviews(api, ids)
    rows = list(api.read("wb_reviews"))
    if len(api.issues) != previous or not rows or any(r["rating"] not in range(1, 6) for r in rows):
        raise ValueError()
    low = [r for r in rows if r["rating"] <= 3]
    ratings = dict(n=len(rows), low=len(low), avg=round(_sum(rows, "rating") / len(rows), 2),
                   unanswered=sum(r["answer"] is False for r in low),
                   themes=Counter(k for r in low for k in r["mentions"]).most_common(5),
                   top=Counter(r["item"] for r in low).most_common(5))
    data["review"] = [ratings, *data.get("review", [])[1:]]
    data["marketingDates"]["wbReviews"] = str(api.end)


def _ozon(data, folder, months, log):
    path = folder / "ozon_order_coverage.jsonl"
    coverage = _read(path if path.is_file() else folder / "ozon_coverage.jsonl")
    loaded = {r["date"] for r in coverage if r["orders_loaded"] is True}
    orders = _read(folder / "ozon_orders.jsonl")
    for first, last in months:
        rows = [r for r in orders if str(first) <= r["date"] <= str(last)]
        days = {str(first + timedelta(days=i)) for i in range((last-first).days + 1)}
        # A successful request alone does not prove that dates without rows had zero sales.
        if not days <= loaded or days != {r["date"] for r in rows} or (
                len({(r["date"], str(r["sku"])) for r in rows}) != len(rows)):
            log(f"Ozon. Неполные заказы за {first:%m.%Y}. Оставлен предыдущий срез.")
            continue
        def sums(batch):
            return dict(units=_sum(batch, "ordered_units"), amount=_sum(batch, "ordered_amount"))
        period = dict(label=f"{first} / {last}", **sums(rows),
                      bySku=[dict(id=sku, **sums(group))
                             for sku, group in _group(rows, "sku").items()])
        data["ozorders"] = [r for r in data["ozorders"] if not (
            r["label"] == period["label"] or ("bySku" in r and r["label"][:7] == str(first)[:7])
        )] + [period]
        dates = data["marketingDates"]
        dates["ozOrders"] = max(dates["ozOrders"], str(last))


def update(data: dict, wb_folder: Path, oz_folder: Path, wb_token: str, log) -> None:
    """Keep earlier snapshots if an optional endpoint fails. Never log response bodies."""
    end = date.fromisoformat(data["end"])
    baseline = data.get("baseline", str(END))
    dates = data.setdefault("marketingDates", {})
    for key in ("wbFunnel", "wbAds", "wbReviews", "ozOrders"):
        dates.setdefault(key, baseline)
    start = date.fromisoformat(baseline).replace(day=1)
    months = [(a, b) for a, b in _months(start, end)
              if b == end or (wb_folder / f"wb_funnel_{a:%Y%m}.jsonl").is_file()]
    if not months:
        return
    try:
        _ozon(data, oz_folder, months, log)
    except Exception:
        log("Ozon. Не удалось обновить заказы. Доступны предыдущие срезы.")
    api = None
    try:
        if wb_token:
            mask = check_wb(wb_token)
            ids = {int(i["id"]) for i in data["items"] if i["m"] == "WB"}
            api = Reader("WB", wb_token, "", log, Event(), root=wb_folder / "marketing", end=end)
            if mask & (1 << 6):
                api.run("WB. Продвижение", lambda: audience.wb_ads(api, ids, start=months[0][0]))
            if mask & (1 << 7):
                api.run("WB. Отзывы", lambda: _reviews(data, api, ids))
    except Exception:
        log("WB. Реклама и отзывы недоступны. Сохранены предыдущие срезы.")
    finally:
        if api:
            api.headers.clear()
    for left, right in months:
        funnel = wb_folder / f"wb_funnel_{left:%Y%m}.jsonl"
        ad_file = api.folder / f"wb_ads_{left:%Y%m}.jsonl" if api else None
        if ad_file and ad_file.exists():
            try:
                _wb_month(data, funnel, left, right, _read(ad_file))
                continue
            except Exception:
                log(f"WB. Не удалось сверить воронку и рекламу за {left:%m.%Y}.")
        try:
            _wb_month(data, funnel, left, right, None)
        except Exception:
            log(f"WB. Нет полной воронки за {left:%m.%Y}. Сохранён предыдущий срез.")
