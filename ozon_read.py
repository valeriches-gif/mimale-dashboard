"""Read-only Ozon Seller exports. Only confirmed brand SKUs enter the ledger."""
from datetime import timedelta

BASE = "https://api-seller.ozon.ru"
ATTR = BASE + "/v4/product/info/attributes"
SEARCH = BASE + "/v1/description-category/attribute/values/search"
INFO = BASE + "/v3/product/info/list"
ANALYTICS = BASE + "/v1/analytics/data"
DAY = BASE + "/v1/finance/accrual/by-day"
TYPES = BASE + "/v1/finance/accrual/types"


def _pick(row, *fields):
    return {k: row[k] for k in fields if k in row}


def _pages(api, url, body, field):
    cursor, seen = "", set()
    received = 0
    while True:
        page = api.call(url, {**body, "last_id": cursor}, interval=0.35)
        if not isinstance(page, dict) or not isinstance(page.get(field), list):
            raise ValueError("Ozon не вернул ожидаемый список.")
        received += len(page[field])
        total = int(page.get("total_items") or page.get("total") or 0) if url == ATTR else 0
        if not page[field]:
            if total > received:
                raise ValueError("Ozon вернул неполный каталог.")
            return
        yield from page[field]
        if url == ATTR:
            if total and received >= total:
                return
            if not total and len(page[field]) < body.get("limit", 0) and not page.get("has_next"):
                return
        cursor = page.get("last_id")
        if not cursor:
            if page.get("has_next") or total > received:
                raise ValueError("Ozon не передал курсор следующей страницы.")
            return
        if cursor in seen:
            raise ValueError("Ozon повторил курсор выгрузки.")
        seen.add(cursor)


def _brands(api, card, cache):
    # Ozon uses 31 for clothing and 85 for the general brand directory.
    names = set()
    for attr in card.get("attributes") or []:
        if str(attr.get("id")) not in {"31", "85"}:
            continue
        for value in attr.get("values") or []:
            text = str(value.get("value") or "").strip()
            if text:
                names.add(text)
                continue
            code = value.get("dictionary_value_id")
            key = (card.get("description_category_id"), card.get("type_id"), int(attr["id"]))
            if not code or not all(key):
                continue
            if key not in cache:
                cache[key] = {}
                def search():
                    response = api.call(SEARCH, dict(description_category_id=int(key[0]),
                        type_id=int(key[1]), attribute_id=key[2], value="Mimale", limit=100), interval=1.1)
                    cache[key] = {str(v["id"]): v["value"] for v in response["result"] if v.get("value")}
                api.run("Ozon. Проверяю справочник брендов", search)
            if str(code) in cache[key]:
                names.add(cache[key][str(code)])
    return sorted(names)


def _catalog(api):
    items, candidates, cache = {}, {}, {}

    def scan(visibility):
        body = {"filter": {"visibility": visibility}, "limit": 100}
        for p in _pages(api, ATTR, body, "result"):
            pid = str(p["id"])
            brands = _brands(api, p, cache)
            row = dict(product_id=pid, brand=" / ".join(brands),
                       name=p.get("name"), offer_id=p.get("offer_id"),
                       archived=visibility == "ARCHIVED", sku=None, skus=[], stocks=None)
            if brands and all(api.brand(b) for b in brands):
                items[pid] = row
                candidates.pop(pid, None)
            elif pid not in items:
                candidates[pid] = row

    for mode in ("ALL", "ARCHIVED"):
        api.run("Ozon, каталог " + mode, lambda: scan(mode))
    api.note(f"Ozon. Карточек в каталоге — {len(items)+len(candidates)}, совпадений по бренду — {len(items)}.")
    # No title-based guesses. Ask the owner locally if Ozon uses a different brand spelling.
    check = getattr(api, "choose_products", None)
    review = {k:v for k,v in candidates.items() if not items or not v["brand"] or
              any(s in v["brand"].casefold() for s in ("mimale", "мимале"))}
    if review and check:
        selected = check(review)
        for pid in selected:
            if pid in review:
                items[pid] = dict(candidates.pop(pid), confirmed_by_owner=True)
        api.note(f"Ozon. Вручную подтверждено карточек — {len(selected)}.")
    unknown = sum(not r["brand"] for r in candidates.values())
    if unknown:
        api.warnings(f"Ozon. Пропущено карточек без подтверждённого бренда — {unknown}.")
    if not items:
        api.warnings("Ozon. Нет подтверждённых карточек Mimale Baby. Сбор по SKU остановлен.")
        return set()

    api.save("ozon_matched", list(items.values()))

    def enrich(ids):
        data = api.call(INFO, {"product_id": ids}, interval=0.25)
        for p in data["items"]:
            key = str(p["id"])
            if key not in items:
                continue
            row = items[key]
            row.update(_pick(p, "offer_id", "name", "price", "currency_code",
                             "old_price", "min_price", "is_autoarchived", "visibility_details",
                             "is_archived", "created_at"))
            row["is_created"] = (p.get("statuses") or {}).get("is_created")
            row["status_name"] = (p.get("statuses") or {}).get("status_name")
            stocks = p.get("stocks")
            if isinstance(stocks, dict):
                stocks = stocks.get("stocks")
            if isinstance(stocks, list):
                row["stocks"] = [_pick(s, "source", "sku", "present", "reserved")
                                 for s in stocks]
            sources = [p, *(p.get("sources") or []), *(row["stocks"] or [])]
            row["skus"] = sorted({str(s["sku"]) for s in sources
                                  if s.get("sku") and str(s["sku"]) != "0"})
            if p.get("sku") and str(p["sku"]) != "0":
                row["sku"] = str(p["sku"])

    ids = list(items)
    for i in range(0, len(ids), 500):
        api.run("Ozon, SKU и остатки", lambda: enrich(ids[i:i+500]))
    rows = list(items.values())
    api.save("ozon_catalog", rows)
    missing = sum(not r["skus"] for r in rows)
    no_stock = sum(r["stocks"] is None for r in rows)
    if missing or no_stock:
        api.warnings(f"Ozon. Карточек без SKU — {missing}, без сведений об остатках — {no_stock}.")
    return {sku for row in rows for sku in row["skus"]}


def _order_period(api, first, last, skus, quota):
    body = {"date_from": str(first), "date_to": str(last), "dimension": ["sku", "day"],
            "metrics": ["revenue", "ordered_units"], "limit": 1000, "offset": 0}
    out, seen = [], set()
    while True:
        if next(quota, None) is None:
            raise ValueError("Ozon. Лимит попыток получения аналитики за запуск исчерпан.")
        page = api.call(ANALYTICS, dict(body), interval=61)["result"]["data"]
        if not isinstance(page, list):
            raise ValueError("Ozon. Нет списка показателей.")
        for item in page:
            sku, day = (str(d["id"]) for d in item["dimensions"])
            if (sku, day) in seen or not str(first) <= day <= str(last):
                raise ValueError("Ozon. Повтор строки или дата вне периода.")
            seen.add((sku, day))
            if sku in skus:
                revenue, units = item["metrics"]
                out.append(dict(date=day, sku=sku, ordered_amount=revenue, ordered_units=units))
        if len(page) < body["limit"]:
            return out
        body["offset"] += len(page)


def _fee(row):
    return _pick(row, "type_id", "accrued")


def _split(acc, day, skus):
    """Keep order-wide totals only if every line belongs to the brand."""
    header = dict(date=str(day), **_pick(acc, "accrued_category", "accrual_id"))
    posting = acc.get("posting") or {}
    products = posting.get("products") or []
    groups = (acc.get("item_fees") or {}).get("fees") or []
    lines = products + groups
    fees = [_fee(f) for f in (acc.get("container_fees") or {}).get("fees") or []]
    if acc.get("non_item_fee"):
        fees.append(_fee(acc["non_item_fee"]))
    if not lines:
        return None, dict(**header, fees=fees, total_amount=acc.get("total_amount"))
    selected, selected_fees = [], []
    for p in products:
        if str(p.get("sku")) not in skus:
            continue
        commission = _pick(p.get("commission") or {}, "seller_price", "sale_price",
                           "commission", "sale_amount",
                           "sale_commission", "commission_ratio", "bonus", "coinvestment",
                           "discount", "amount", "total_accrued")
        delivery = p.get("delivery") or {}
        selected.append(dict(sku=str(p["sku"]), quantity=p.get("quantity"),
                             commission=commission, delivery_total=delivery.get("total_accrued"),
                             services=[_fee(s) for s in delivery.get("services") or []]))
    for g in groups:
        if str(g.get("sku")) in skus:
            selected_fees.append(dict(sku=str(g["sku"]), quantity=g.get("quantity"),
                                      fees=[_fee(f) for f in g.get("fees") or []]))
    n = len(selected) + len(selected_fees)
    other = dict(**header, fees=fees, total_amount=None) if fees else None
    if not n:
        return None, other
    mixed = n != len(lines)
    return dict(**header, products=selected, item_fees=selected_fees,
                delivery_schema=posting.get("delivery_schema"), mixed=mixed,
                total_amount=None if mixed or fees else acc.get("total_amount")), other


def _finance_day(api, day, skus):
    linked, unallocated, seen = [], [], set()
    for acc in _pages(api, DAY, {"date": str(day)}, "accruals"):
        if acc.get("date") and str(acc["date"])[:10] != str(day):
            raise ValueError("Ozon вернул начисления за другую дату.")
        key = acc.get("accrual_id")
        if key and key in seen:
            raise ValueError("Ozon вернул повтор начисления за один день.")
        seen.add(key)
        own, separate = _split(acc, day, skus)
        if own:
            linked.append(own)
        if separate:
            unallocated.append(separate)
    return linked, unallocated


def _types(api):
    data = api.call(TYPES, {})
    if not data.get("accrual_types"):
        raise ValueError("Ozon. Справочник типов начислений пуст.")
    api.save("ozon_types", [_pick(t, "id", "name", "description")
                            for t in data["accrual_types"]])


def collect(api, start, end, *, orders_start=None):
    if start > end or (orders_start is not None and orders_start > start):
        raise ValueError("Проверьте границы периода Ozon.")
    skus = _catalog(api)
    if not skus:
        return
    api.note(f"Ozon. Подтверждено SKU Mimale Baby — {len(skus)}.")
    orders, ledger, separate = [], [], []
    since = orders_start or start
    status = {str(since + timedelta(days=i)): dict(date=str(since + timedelta(days=i)),
              orders_loaded=False, finance_loaded=False) for i in range((end-since).days+1)}
    api.run("Ozon, справочник начислений", lambda: _types(api))
    quota = iter(range(50))
    for kind in ("finance", "orders"):
        last, consecutive = end, 0
        begin = start if kind == "finance" else since
        if kind == "orders":
            api.note("Ozon. Заказы запрашиваются с паузой в минуту. Доступная история "
                     "зависит от подписки. Отсутствие строк не подтверждает нулевые продажи.")
        while last >= begin:
            first = last if kind == "finance" else max(begin, last - timedelta(days=27))

            def read():
                if kind == "finance":
                    mine, other = _finance_day(api, first, skus)
                    ledger.extend(mine)
                    separate.extend(other)
                else:
                    orders.extend(_order_period(api, first, last, skus, quota))

            ok = api.run(f"Ozon {kind} {first} — {last}", read)
            if ok:
                consecutive = 0
                for i in range((last-first).days+1):
                    status[str(first + timedelta(days=i))][kind + "_loaded"] = True
            else:
                consecutive += 1
                if consecutive >= 3:
                    break
            if kind == "finance" and (end-last).days % 30 == 0:
                api.note(f"Ozon. Обработаны начисления по {last} в обратном порядке.")
            last = first - timedelta(days=1)
        gaps = sum(not row[kind + "_loaded"] for day, row in status.items() if day >= str(begin))
        if gaps:
            api.warnings(f"Ozon {kind}. Не загружено дней — {gaps}. См. ozon_coverage.")
        if kind == "finance":
            api.save("ozon_accruals", ledger)
            api.save("ozon_unallocated", separate)
            if separate or any(r["mixed"] for r in ledger):
                api.warnings("Ozon. Общие услуги вынесены отдельно. У смешанных отправлений "
                             "сохранены позиции бренда без общей суммы.")
        else:
            api.save("ozon_orders", orders)
            if orders_start is not None:
                api.save("ozon_order_coverage", [
                    dict(date=day, orders_loaded=row["orders_loaded"]) for day, row in status.items()])
            if orders and min(r["date"] for r in orders) > str(since):
                api.warnings("Ozon. Первая строка заказов за " + min(r["date"] for r in orders)
                             + ". Ранние даты нужно сверить с доступным периодом аналитики.")
        api.save("ozon_coverage", [r for day, r in status.items() if day >= str(start)])
    if not orders or not ledger:
        api.warnings("Ozon. Одна из выгрузок пуста. Проверьте период и доступ к аналитике.")
    return skus
