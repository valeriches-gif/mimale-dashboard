"""Локальная выгрузка отчётов WB. Все даты операций и срезов в МСК."""
from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

FINANCE = "https://finance-api.wildberries.ru/api/finance/v1/sales-reports/detailed"
FUNNEL = "https://seller-analytics-api.wildberries.ru/api/analytics/v3/sales-funnel/products"
MSK = timezone(timedelta(hours=3))
DAY = timedelta(days=1)
FIELDS = """reportId dateFrom dateTo currency reportType rrdId subjectName nmId brandName
vendorCode title techSize sku docTypeName quantity retailPrice retailAmount commissionPercent
officeName sellerOperName orderDt saleDt rrDate retailPriceWithDisc deliveryAmount returnAmount
deliveryService ppvzSalesCommission forPay acquiringFee bonusTypeName penalty additionalPayment
paidStorage deduction paidAcceptance cashbackAmount cashbackDiscount cashbackCommissionChange
paymentSchedule deliveryMethod""".split()
PRODUCT = "nmId title vendorCode brandName subjectName productRating feedbackRating".split()


def _months(start, end):
    while start <= end:
        last = min(end, start.replace(day=monthrange(start.year, start.month)[1]))
        yield start, last
        start = last + DAY


def _details(api, first, last, period):
    cursor = 0
    while True:
        rows = api.call(FINANCE, {"dateFrom": first.isoformat(), "dateTo": last.isoformat(),
                        "period": period, "rrdId": cursor, "limit": 25000,
                        "fields": FIELDS}, interval=61)
        if rows is None:  # WB подтверждает конец выгрузки только ответом 204.
            return
        if not isinstance(rows, list) or not rows or int(rows[-1]["rrdId"]) <= cursor:
            raise ValueError("WB не подтвердил конец детализации или повторил страницу")
        cursor = int(rows[-1]["rrdId"])
        yield from rows


def _finance(api, start, end, today, ids, period):
    weekly = period == "weekly"
    first = start - start.weekday() * DAY if weekly else start
    last = min(end + (6 - end.weekday()) * DAY, today - DAY) if weekly else end
    branded, common = defaultdict(list), defaultdict(list)
    latest = first - DAY
    seen = set()
    skipped = 0
    for row in _details(api, first, last, period):
        latest = max(latest, date.fromisoformat(row["dateTo"][:10]))
        day = date.fromisoformat(row["rrDate"][:10])
        if not start <= day <= end:
            continue
        key = (row["reportId"], row["rrdId"])
        if key in seen:
            raise ValueError("WB повторил строку детализации")
        seen.add(key)
        name = (row.get("brandName") or "").strip()
        if name and api.brand(name):
            target = branded
        elif not name:
            if row.get("nmId") not in (0, "0", None, "") or row.get("vendorCode"):
                skipped += 1
                continue
            target = common
        else:
            continue
        target[day.strftime("%Y%m")].append({k: row[k] for k in FIELDS if k in row})
    for month, _ in _months(start, end):
        tag = month.strftime("%Y%m")
        own, other = ("finance", "unallocated") if weekly else ("daily", "daily_unallocated")
        api.save(f"wb_{own}_{tag}", branded[tag])
        api.save(f"wb_{other}_{tag}", common[tag])
        ids.update(int(r["nmId"]) for r in branded[tag] if int(r.get("nmId") or 0) > 0)
    if skipped:
        api.warnings(f"WB пропустил товарные строки без бренда ({skipped}). Принадлежность не установлена.")
    if any(common.values()):
        api.warnings("WB сохранил общие строки без бренда отдельно для сверки расходов кабинета.")
    if not any(branded.values()):
        api.warnings(f"WB за {start} — {end} в отчётах {period} нет строк Mimale Baby.")
    return latest


def _funnel(api, first, last, ids, stocks, prefix="wb_funnel"):
    interval = {"start": first.isoformat(), "end": last.isoformat()}
    result, seen = [], set()
    offset = 0
    while True:
        # Сверяем локально, чтобы не потерять отличия в регистре и пробелах бренда.
        resp = api.call(FUNNEL, {"selectedPeriod": interval, "skipDeletedNm": False,
                        "offset": offset, "limit": 1000}, interval=21)
        if resp == []:
            break
        data = resp["data"]
        rows = data["products"]
        if not isinstance(rows, list):
            raise ValueError("Некорректный ответ воронки WB")
        stamp = datetime.now(MSK).isoformat(timespec="seconds")
        for item in rows:
            card = item["product"]
            nm = int(card["nmId"])
            if nm in seen:
                raise ValueError("Повтор артикула при загрузке воронки WB")
            seen.add(nm)
            if not api.brand(card.get("brandName") or ""):
                continue
            product = {k: card[k] for k in PRODUCT if k in card}
            result.append({"product": product, "selected": item["statistic"]["selected"],
                           "currency": data.get("currency"), "requestedPeriod": interval})
            if isinstance(card.get("stocks"), dict) and card["stocks"]:
                stocks.setdefault(nm, {**product, "stocks": card["stocks"], "observedAt": stamp})
        offset += len(rows)
        if len(rows) < 1000:
            break
    api.save(f"{prefix}_{first:%Y%m}", result)
    ids.update(int(item["product"]["nmId"]) for item in result)
    if not result:
        api.warnings(f"WB за {first} — {last} в воронке нет товаров Mimale Baby.")


def collect(api, start, end, *, funnel_start=None):
    """Возвращает только идентификаторы подтверждённых товаров бренда."""
    today = datetime.now(MSK).date()
    ids, stocks = set(), {}
    if end >= today:
        api.warnings("WB учитывает только завершённые дни по Москве.")
        end = today - DAY
    if end < start:
        return ids

    def finance():
        latest = _finance(api, start, end, today, ids, "weekly")
        if latest < end:
            since = max(start, latest + DAY, today - 14 * DAY)
            if since > latest + DAY:
                api.warnings(f"WB не подтвердил недельные отчёты до {end}. Проверьте полноту периода.")
            if since <= end:
                api.warnings(f"WB за {since} — {end} дневные данные предварительные и сохранены отдельно.")
                _finance(api, since, end, today, ids, "daily")

    api.run("WB. Финансовая детализация", finance)
    funnel_start = funnel_start or start
    first = max(funnel_start, today - 364 * DAY)
    if first > funnel_start:
        api.warnings(f"Воронка WB доступна за последние 365 дней. Начало доступного окна {first}.")
    for left, right in reversed(list(_months(first, end))):
        if not api.run(f"WB. Воронка {left:%m.%Y}",
                       lambda: _funnel(api, left, right, ids, stocks)):
            api.warnings(f"WB. Загрузка воронки остановлена на месяце {left:%m.%Y}.")
            break
    if first <= date(2026, 11, 1) and end == date(2026, 12, 18):
        api.run("WB. Сравнение за 1–18 ноября", lambda: _funnel(
            api, date(2026, 11, 1), date(2026, 11, 18), ids, {}, "wb_compare"))
    api.save("wb_stock", list(stocks.values()))
    api.save("wb_nmids", [{"nmId": nm} for nm in sorted(ids)])
    if not stocks:
        api.warnings("WB не вернул текущие остатки бренда.")
    return ids
