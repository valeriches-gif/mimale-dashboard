"""Merge overlapping *verified* full days into the existing, authenticated report."""
import base64
import gzip
import hashlib
import json
import math
import re
from datetime import date, timedelta
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from access import SafeError
from . import build


def open_report(path=None, secret=None):
    raw = Path(path or build.ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    secret = secret or build.passphrase()
    try:
        box = json.loads(re.search(r"^const payload=(\{[^\n]+\});$", raw, re.M)[1])
        if set(box) - {"members"} != {"salt", "iv", "rounds", "cipher"} or box["rounds"] != build.ROUNDS:
            raise ValueError()
        salt, iv, cipher = [base64.b64decode(box[k], validate=True) for k in ("salt", "iv", "cipher")]
        if len(iv) != 12 or len(salt) != 16:
            raise ValueError()
        key = hashlib.pbkdf2_hmac("sha256", secret, salt, build.ROUNDS, dklen=32)
        return json.loads(gzip.decompress(AESGCM(key).decrypt(iv, cipher, build.CONTEXT)))
    except Exception:
        raise SafeError("Не удалось открыть предыдущий отчёт. Проверьте пароль и файл сайта.") from None


def render(data, secret, members=None):
    payload = gzip.compress(json.dumps(data, ensure_ascii=False, allow_nan=False,
                                       separators=(",", ":")).encode(), mtime=0)
    hosted = build.encrypted(data, payload, secret, members)
    if secret.decode() in hosted or '"plain":' in hosted:
        raise SafeError("Нарушена проверка шифрования. Публикация отменена.")
    return hosted, build.html({"plain": build.b64(payload)})


def window(data, end):
    # Re-read at least 3 weeks. Replace WB preliminary daily rows by settled weekly rows.
    first = min(date.fromisoformat(data["end"]), end - timedelta(days=20))
    if data["extra"].get("wbPreliminaryFrom"):
        first = min(first, date.fromisoformat(data["extra"]["wbPreliminaryFrom"]))
    first -= timedelta(days=first.weekday())
    return max(first, date.fromisoformat(data["start"]))


def _history(old, current, first, key):
    return [r for r in old.get(key, []) if r[0] < first] + current.get(key, [])


def merge(data, fresh, end):
    first, last = fresh["start"], fresh["end"]
    prev, new = data["extra"], fresh["extra"]
    if not (data["start"] <= first <= data["end"] <= last == str(end)
            and last == new["wbEnd"] == new["ozonEnd"] and not new["warnings"]):
        raise SafeError("Периоды WB и Ozon не прошли сверку. Предыдущий отчёт сохранён.")
    if prev.get("wbPreliminaryFrom") and prev["wbPreliminaryFrom"] < first:
        raise SafeError("Не проверены предварительные дни WB.")
    if prev.get("mixedCount") and "mixedDays" not in prev:
        # One-time upgrade from the original authenticated snapshot.
        old = build.ledger(build.ROOT)
        if old["end"] != data["end"] or old["rows"] != data["rows"]:
            raise SafeError("Требуется сверка истории смешанных начислений.")
        prev["mixedDays"] = old["extra"]["mixedDays"]
    rows = _history(data, fresh, first, "rows")
    if (not fresh["rows"] or any(not first <= r[0] <= last for r in fresh["rows"])
            or len({tuple(r[:3]) for r in rows}) != len(rows)):
        raise SafeError("Пропуск или повтор в новых операциях.")
    for market in ("WB", "Ozon"):
        if not any(r[1] == market for r in fresh["rows"]) and any(
                r[0] >= first and r[1] == market for r in data["rows"]):
            raise SafeError(f"{market} вернул пустой отчёт за ранее проверенный период.")
    mixed = _history(prev, new, first, "mixedDays")
    credit = _history(prev, new, first, "credit")
    extra = {k: v for k, v in new.items() if k not in ("wbSource", "ozonSource")}
    extra.update(credit=credit, principal=round(sum(r[1] for r in credit), 2),
                 interest=round(sum(r[2] for r in credit), 2), mixedDays=mixed,
                 mixedAmount=round(sum(r[2] for r in mixed), 2), mixedCount=sum(r[1] for r in mixed),
                 ozonFirst=min((r[0] for r in rows if r[1] == "Ozon"), default=None))
    data.update(rows=rows, end=last, extra=extra)


def _costs(data, items, overrides):
    for key, v in overrides.items():
        m, sku = key.split(":")
        if (type(v) not in (int, float) or not 0 < v < 10000000 or (m, sku) not in items):
            raise SafeError("Проверьте строки себестоимости в work/unit_overrides.json.")
        items[m, sku]["unit"] = v
    for _, m, sku, sold, returned, *_ in data["rows"]:
        if not sku:
            continue
        if not str(sku).isdigit() or (m, sku) not in items:
            raise SafeError("Не найден артикул операции в каталоге. Проверьте справочник.")
        if (sold or returned) and not (items[m, sku].get("unit") or 0) > 0:
            raise SafeError(f"Нужна себестоимость {m}:{sku} в work/unit_overrides.json. Отчёт сохранён.")


def _price(value):
    try:
        result = float(value)
        return result if 0 < result < 100000000 else None
    except (ValueError, TypeError):
        return None


def _prices(data, items, catalog, today):
    p = data["prices"]
    old_date = p["date"]
    n, limits = 0, 0
    for row in p["rows"]:
        row.setdefault("baselineStage", row["stage"])
        code = str(row["id"])
        card, item = catalog.get(code), items.get(("Ozon", code))
        row.setdefault("priceDate", old_date)
        row.setdefault("limitDate", old_date)
        if item is None:
            # Some historical price scenarios have no corresponding seller card.
            row.update(fbo=None, fbs=None)
            continue
        row.update(fbo=item["fbo"], fbs=item["fbs"])
        if item.get("unit") and item["unit"] != row.get("unit"):
            row["unit"] = item["unit"]
            if row.get("risk") is not None:
                full = row["unit"] + row["risk"] + p["extra"]
                row["guard"] = 10 * math.ceil(max((full + p["common"] + 100) / p["rate"],
                                                   (full + p["stress"]) / p["stressRate"]) / 10)
        if not card or card.get("currency_code") != "RUB":
            continue
        before = [row["seller"], row["limit"]]
        price = _price(card.get("price"))
        if price:
            row.update(seller=price, priceDate=today)
            n += 1
        if price and "min_price" in card:
            v = _price(card["min_price"])
            if v is not None or card["min_price"] in ("0", "0.00", "", 0):
                row.update(limit=v, limitDate=today)
                limits += 1
        if [row["seller"], row["limit"]] != before:
            row.setdefault("previous", before)
        # A stock number by itself is not proof that the listing is visible.
        status = str(card.get("status_name") or "").strip().casefold()
        if item.get("archive") or status in ("снят с продажи", "в архиве", "заблокирован"):
            row["stage"] = "off"
        elif status == "в продаже":
            row["stage"] = "live"
        elif status in ("нет в продаже", "нет на складе", "нет на складах"):
            row["stage"] = "ready"
    if n:
        p["date"] = today
    if n != len(p["rows"]) or limits != len(p["rows"]):
        data["extra"]["warnings"].append("По части цен или лимитов Ozon остался прошлый срез. Даты указаны в таблице.")


def inventory(data, wb, oz, today, overrides=None):
    items = {(x["m"], str(x["id"])): x for x in data["items"]}
    for x in items.values():
        x.update(fbo=None, fbs=None, stock=None, days=None)
    seen, cards = set(), {}
    for market, folder, name in (("WB", wb, "wb_stock"), ("Ozon", oz, "ozon_catalog")):
        for x in build.readlines(folder / (name + ".jsonl")):
            sku = str(x["nmId" if market == "WB" else "sku"])
            key = market, sku
            if key in seen or not sku.isdigit():
                raise SafeError(f"Проверьте артикулы {market} в остатках.")
            seen.add(key)
            if key not in items:
                item = dict(m=market, id=sku, n=x.get("vendorCode" if market == "WB" else "offer_id") or sku,
                            t=x.get("title" if market == "WB" else "name") or "", unit=None,
                            parent=sku if market == "WB" else None, actual=None, model=None, size=None)
                items[key] = item
                data["items"].append(item)
            item = items[key]
            stocks = x["stocks"]
            if market == "WB":
                fbo, fbs = stocks["wb"], stocks["mp"]
            else:
                cards[sku] = x
                item["archive"] = bool(x.get("is_archived") or x.get("is_autoarchived") or x.get("archived"))
                fbo, fbs = (sum(r["present"] for r in stocks if r["source"] == k)
                            if stocks else None for k in ("fbo", "fbs"))
            item.update(fbo=fbo, fbs=fbs, stock=fbo + fbs if fbo is not None and fbs is not None else None)
        if not any(m == market for m, _ in seen):
            raise SafeError(f"Не получены остатки {market}.")
    _costs(data, items, overrides or {})
    data["stockDates"] = {"WB": today, "Ozon": today}
    _prices(data, items, cards, today)
