"""Verify and manage read-only marketplace credentials on the owner's computer."""
import base64
from datetime import datetime, timedelta
import json
import re
from threading import Event

from access import MSK, OZ, Reader, SafeError, check_wb, normalized
from ozon_read import INFO
from wb_read import FUNNEL
from . import snapshot, vault


_CATEGORIES = ((13, "Финансы"), (2, "Аналитика"), (6, "Продвижение"), (7, "Вопросы и отзывы"))
_WB_FORMAT = re.compile(r"[A-Za-z0-9_-]+={0,2}\.[A-Za-z0-9_-]+={0,2}\.[A-Za-z0-9_-]+={0,2}")
_OZON_FORMAT = re.compile(r"[a-zA-Z0-9_-]{12,512}")
_SITE_PASSWORD = re.compile(r"(?:[A-Z2-9]{5}-){4}[A-Z2-9]{5}|MB-[A-Z2-9]{8}(?:-[A-Z2-9]{6}){5}", re.I)
_CLIENT = re.compile(r"[1-9][0-9]{0,19}")


def _market(name):
    if name not in ("WB", "Ozon"):
        raise SafeError("Выберите Wildberries или Ozon.")


def _default_client():
    try:
        value = vault.FILE.with_name("client_id.txt").read_text(encoding="utf-8-sig").strip()
        if _CLIENT.fullmatch(value):
            return value
    except (OSError, UnicodeError):
        pass
    return ""


def _expires(token):
    body = token.split(".")[1]
    fields = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    return datetime.fromtimestamp(int(fields["exp"]), MSK)


def _permissions(token):
    mask = check_wb(token)
    if mask < 0 or not all(mask & (1 << bit) for bit in (13, 2)):
        raise SafeError("WB. Нужен персональный токен с категориями «Финансы» и «Аналитика».")
    return ["Только чтение"] + [title for bit, title in _CATEGORIES if mask & (1 << bit)]


def status() -> dict:
    """Only allowlisted presentation fields leave the backend. No token fragments."""
    records = vault.accounts()
    wb, oz = records.get("WB", {}), records.get("Ozon", {})
    summary = {
        "WB": dict(saved=bool(wb), connected=False, permissions=[], checked=wb.get("checked"),
                   expires=None, expired=False),
        "Ozon": dict(saved=bool(oz), connected=bool(oz), permissions=["Admin read only"] if oz else [],
                     checked=oz.get("checked"), client=oz["client"] if oz else _default_client()),
    }
    if wb:
        try:
            expires = _expires(wb["key"])
            summary["WB"].update(expires=expires.date().isoformat(), expired=expires <= datetime.now(MSK))
            summary["WB"].update(permissions=_permissions(wb["key"]), connected=True)
        except (ValueError, KeyError, TypeError, IndexError, OSError, OverflowError, SafeError):
            pass
    return summary


def _verify_wb(api, report):
    api.verify()
    ids = {int(row["id"]) for row in report["items"] if row["m"] == "WB"}
    if not ids:
        raise SafeError("В предыдущем отчёте нет карточек для сверки WB.")
    yesterday = str(datetime.now(MSK).date() - timedelta(days=1))
    result = api.call(FUNNEL, {"selectedPeriod": {"start": yesterday, "end": yesterday},
                               "nmIds": sorted(ids)[:1000], "skipDeletedNm": False,
                               "offset": 0, "limit": 1000})
    products = (result or {}).get("data", {}).get("products", [])
    if not any(int(p["product"]["nmId"]) in ids and api.brand(p["product"]["brandName"])
               for p in products):
        raise SafeError("В этом кабинете WB нет знакомых артикулов Mimale Baby. Проверьте токен.")


def _verify_ozon(api, report):
    roles = api.call(OZ + "/v1/roles", {}).get("roles", [])
    names = {normalized(r.get("name", r.get("role", "")) if isinstance(r, dict) else r)
             for r in roles}
    if len(roles) != 1 or names != {"adminreadonly"}:
        raise SafeError("Ozon. Создайте ключ с одной ролью Admin read only.")
    expected = {(str(row["route"]), str(row["id"])) for row in report["prices"]["rows"]
                if str(row.get("route")).isdigit()}
    if not expected:
        raise SafeError("В предыдущем отчёте нет карточек для сверки Ozon.")
    result = api.call(INFO, {"product_id": sorted({pid for pid, _ in expected})[:500]})
    if not any((str(p["id"]), str(p["sku"])) in expected for p in result["items"]):
        raise SafeError("Проверьте Client ID и ключ Ozon. Артикулы не совпали с отчётом.")


def connect(market: str, key: str, client: str = "") -> None:
    """An empty key rechecks this exact saved account. Only verified keys are persisted."""
    _market(market)
    if not isinstance(key, str) or not isinstance(client, str):
        raise SafeError("Проверьте поля подключения.")
    old = vault.accounts().get(market)
    if not key:
        if not old:
            raise SafeError("Вставьте ключ для первого подключения.")
        if market == "Ozon" and client and client != old["client"]:
            raise SafeError("Введите новый ключ Ozon для изменённого Client ID.")
        key = old["key"]
    record = {"key": key}
    try:
        if market == "WB":
            if client or not 12 <= len(key) <= 8192 or not _WB_FORMAT.fullmatch(key):
                raise SafeError("WB. Вставьте только токен целиком, без пробелов и ссылок.")
            _permissions(key)
            _expires(key)
        else:
            client = client or (old["client"] if old else _default_client())
            if not _CLIENT.fullmatch(client):
                raise SafeError("В поле Client ID вставьте цифры из настроек Ozon.")
            # Never forward a pasted dashboard password to an external API.
            if not _OZON_FORMAT.fullmatch(key) or _SITE_PASSWORD.fullmatch(key):
                raise SafeError("Ozon. Вставьте только ключ Seller API, без пробелов и ссылок.")
            record["client"] = client
        report = snapshot.open_report()
        api = Reader(market, key, client, lambda _: None, Event())
        try:
            (_verify_wb if market == "WB" else _verify_ozon)(api, report)
        finally:
            api.headers.clear()
        record["checked"] = datetime.now(MSK).isoformat(timespec="seconds")
        vault.update(market, old, record)
    except SafeError:
        raise
    except Exception:
        raise SafeError(f"{market}. Не удалось проверить подключение. Проверьте ключ и отчёт.") from None


def disconnect(market: str) -> None:
    """Remove only this local credential. The seller's remote key is not revoked."""
    _market(market)
    old = vault.accounts().get(market)
    if old:
        vault.update(market, old, None)
