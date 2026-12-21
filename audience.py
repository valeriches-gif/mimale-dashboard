"""Читаем показатели рекламы WB и обезличенные сигналы из отзывов."""
from datetime import datetime, time
from urllib.parse import urlencode

from access import WB_AD, WB_FB, OZ, START, MSK
from wb_read import _months

THEMES = {
    "размер": ("размер", "маломер", "большемер", "узк", "коротк"),
    "материал": ("ткан", "материал", "состав", "хлоп", "синтети", "трикотаж"),
    "качество": ("шов", "швы", "нитк", "дыр", "брак", "кнопк", "порва", "затяжк"),
    "стирка": ("стир", "села", "сел после", "линя", "полиня", "катыш"),
    "внешний вид": ("цвет", "фото", "принт", "оттенок"),
    "комплектация": ("комплект", "пересорт", "не тот", "не то ", "не хват"),
    "доставка": ("упаков", "достав", "грязн", "запах"),
}


def signal(r, item, day, stars, answered):
    # Храним только категории упоминаний, без текста, авторов и медиа.
    text = " ".join(str(r.get(k) or "") for k in ("text", "pros", "cons")).casefold()
    return dict(item=str(item), date=str(day), rating=stars, answer=answered,
                mentions=[k for k, words in THEMES.items() if any(w in text for w in words)])


def local_day(stamp):
    return datetime.fromisoformat(stamp).astimezone(MSK).date()


def wb_reviews(api, ids):
    seen, out = set(), []
    for mode in ("false", "true", "archive"):
        for offset in range(0, 200000, 1000):
            q = dict(take=1000, skip=offset, order="dateDesc")
            url = WB_FB
            if mode == "archive":
                url += "/archive"
            else:
                q.update(isAnswered=mode,
                         dateFrom=int(datetime.combine(START, time.min, MSK).timestamp()),
                         dateTo=int(datetime.combine(api.end, time.max, MSK).timestamp()))
            response = api.call(url + "?" + urlencode(q), interval=.45)
            rows = response["data"]["feedbacks"]
            earliest = api.end
            for r in rows:
                day = local_day(r["createdDate"])
                earliest = min(earliest, day)
                p = r["productDetails"]
                nm = int(p["nmId"])
                if r["id"] in seen or not START <= day <= api.end:
                    continue
                if not (api.brand(p.get("brandName")) or (not p.get("brandName") and nm in ids)):
                    continue
                seen.add(r["id"])
                out.append(signal(r, nm, day, r["productValuation"], bool(r.get("answer"))))
            if len(rows) < 1000 or earliest < START:
                break
        else:
            api.warnings("Достигнут предел пагинации отзывов WB.")
        api.save("wb_reviews", out)
        api.wait(.45)


def ozon_reviews(api, ids):
    out, seen, pages = [], set(), set()
    body = dict(limit=100, sort_dir="DESC")
    while True:
        response = api.call(OZ + "/v2/review/list", dict(body), interval=1.1)
        earliest = api.end
        for r in response["reviews"]:
            day = local_day(r["published_at"])
            earliest = min(day, earliest)
            if str(r["sku"]) in ids and START <= day <= api.end and r["id"] not in seen:
                seen.add(r["id"])
                out.append(signal(r, r["sku"], day, r["rating"], None))
        if not response["has_next"] or earliest < START:
            break
        cursor = response["last_id"]
        if not cursor or cursor in pages:
            raise ValueError()
        pages.add(cursor)
        body["last_id"] = cursor
    api.save("ozon_reviews", out)


def wb_ads(api, ids, *, start=START):
    campaigns, cursors = {}, set()
    q = {"statuses": "7,9,11", "limit": 50}
    while True:
        page = api.call(WB_AD + "/v3/adverts?" + urlencode(q), interval=.35)
        for c in page["adverts"]:
            if any(int(p["nmId"]) in ids for p in c["nms"]):
                campaigns[int(c["advertId"])] = c.get("timestamps") or {}
        cursor = page.get("next")
        if not cursor:
            break
        if cursor in cursors:
            raise ValueError()
        cursors.add(cursor)
        q["next"] = cursor

    if not campaigns:
        api.warnings("Не найдены кампании с подтверждёнными артикулами WB. Проверьте историю изменений.")
        return
    api.warnings("Реклама WB отобрана по текущему составу кампаний. Удалённые товары могли не попасть в выборку.")
    for first, last in reversed(list(_months(start, api.end))):
        api.note(f"WB. Реклама за {first:%m.%Y}")
        active = [str(i) for i, t in campaigns.items()
                  if not t.get("created") or local_day(t["created"]) <= last]
        result = []
        for pos in range(0, len(active), 50):
            args = dict(advertIds=",".join(active[pos:pos+50]), beginDate=first, endDate=last)
            data = api.call(WB_AD + "/v4/fullstats?" + urlencode(args), interval=21)
            for row in data["rows"]:
                if int(row["nmId"]) in ids and str(first) <= row["date"] <= str(last):
                    result.append(row)
        api.save(f"wb_ads_{first:%Y%m}", result)
