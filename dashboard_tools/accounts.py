"""Staff credentials stay in the owner's Windows profile.

Every staff member has an independently sealed snapshot. The public selector
routes a password to its ciphertext and carries no name or role.
"""
import gzip
import json
import os
from pathlib import Path
import re
import secrets
from tempfile import NamedTemporaryFile
from unicodedata import normalize

from access import SafeError
from . import build, vault

FILE = build.VAULT / "team.dpapi"
MAX_ACCOUNTS = 10
ROLES = ("analyst", "manager", "stock")
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_PASSWORD = re.compile(r"MB-([A-HJ-NP-Z2-9]{8})(?:-[A-HJ-NP-Z2-9]{6}){5}")
_INVALID = "Не удалось проверить список сотрудников. Проверьте копию team.dpapi."


def _name(value):
    if not isinstance(value, str) or not value.isprintable():
        raise SafeError("Введите имя сотрудника без управляющих символов.")
    value = normalize("NFC", " ".join(value.split()))
    if not 1 <= len(value) <= 64:
        raise SafeError("Имя сотрудника должно содержать от 1 до 64 символов.")
    return value


def _selector(record):
    return _PASSWORD.fullmatch(record["password"])[1]


def _validate(records):
    if not isinstance(records, list) or len(records) > MAX_ACCOUNTS:
        raise SafeError(_INVALID)
    for r in records:
        if (not isinstance(r, dict) or set(r) != {"id", "name", "role", "password"}
                or not all(isinstance(v, str) for v in r.values())
                or not re.fullmatch("[0-9a-f]{32}", r["id"])
                or r["role"] not in ROLES or r["name"] != _name(r["name"])
                or not _PASSWORD.fullmatch(r["password"])):
            raise SafeError(_INVALID)
    if (len({r["id"] for r in records}) != len(records)
            or len({_selector(r) for r in records}) != len(records)
            or len({r["name"].casefold() for r in records}) != len(records)):
        raise SafeError(_INVALID)


def read():
    """Local only. The settings response must use public(read())."""
    try:
        protected = FILE.read_bytes()
    except FileNotFoundError:
        return []
    except OSError:
        raise SafeError("Не удалось открыть список сотрудников.") from None
    try:
        records = json.loads(vault._dpapi(protected, encrypt=False))
    except (ValueError, RecursionError):
        raise SafeError(_INVALID) from None
    _validate(records)
    return records


def save(records):
    """Verify Windows protection before replacing the previous list."""
    _validate(records)
    raw = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode()
    protected = vault._dpapi(raw, encrypt=True)
    if vault._dpapi(protected, encrypt=False) != raw:
        raise SafeError("Не удалось проверить сохранение списка сотрудников.")
    try:
        FILE.parent.mkdir(exist_ok=True)
        stream = NamedTemporaryFile(dir=FILE.parent, suffix=".tmp", delete=False)
        tmp = Path(stream.name)
        try:
            with stream:
                stream.write(protected)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, FILE)
        finally:
            tmp.unlink(missing_ok=True)
    except OSError:
        raise SafeError("Не удалось сохранить список сотрудников в профиле Windows.") from None


def public(records):
    _validate(records)
    return [{k: r[k] for k in ("id", "name", "role")} for r in records]


def _issue(records):
    def random_text(length):
        return "".join(secrets.choice(_ALPHABET) for _ in range(length))

    used = {_selector(r) for r in records}
    selector = random_text(8)
    while selector in used:
        selector = random_text(8)
    # 30 independent base32 characters, excluding the public selector.
    return "MB-" + selector + "-" + "-".join(random_text(6) for _ in range(5))


def change(records, action, id="", name="", role=""):
    """Return a new list for the publisher. Only a new password can be shown."""
    _validate(records)
    if action not in ("create", "role", "reset", "delete"):
        raise SafeError("Неизвестное действие с учётной записью.")
    if action in ("create", "role") and role not in ROLES:
        raise SafeError("Выберите доступную роль сотрудника.")
    result = [r.copy() for r in records]
    if action == "create":
        if len(result) >= MAX_ACCOUNTS:
            raise SafeError("В отчёте можно создать до 10 учётных записей сотрудников.")
        name = _name(name)
        if any(r["name"].casefold() == name.casefold() for r in result):
            raise SafeError("Сотрудник с таким именем уже есть. Уточните имя.")
        record = dict(id=secrets.token_hex(16), name=name, role=role)
        result.append(record)
    else:
        record = next((r for r in result if r["id"] == id), None)
        if record is None:
            raise SafeError("Сотрудник не найден. Обновите список.")
        if action == "delete":
            result.remove(record)
            return result, None
        if action == "role":
            if role == record["role"]:
                raise SafeError("У сотрудника уже есть эта роль.")
            record["role"] = role
    record["password"] = _issue(records)
    _validate(result)
    return result, record["password"]


_ITEM = "m id n t fbo fbs stock archive"
_ANALYST_ITEM = _ITEM + " unit actual days parent size model"
_ANALYST_SECTIONS = ("wh flow detail campaigns placements review ozorders penaltyReasons "
                     "baseline prices inventoryDate costWeek marketingDates")
_EXTRA = ("wbEnd ozonEnd wbPreliminaryFrom ozonFirst credit principal interest mixedAmount "
          "mixedCount mixedDays warnings expenseNote")


def _pick(mapping, keys):
    return {k: mapping[k] for k in keys.split() if k in mapping}


def _report(data, role):
    """Enforce scope before compression. New owner fields are private by default."""
    out = _pick(data, "start end updatedAt")
    out["stockDates"] = _pick(data.get("stockDates", {}), "WB Ozon")
    fields = _ANALYST_ITEM if role == "analyst" else _ITEM
    out["items"] = [_pick(item, fields) for item in data["items"]]
    if role == "analyst":
        out.update(_pick(data, _ANALYST_SECTIONS))
        out["extra"] = _pick(data.get("extra", {}), _EXTRA)
        out["rows"] = [row[:12] for row in data["rows"]]
    elif role == "manager":
        out["rows"] = [row[:6] for row in data["rows"] if row[2]]
    elif role != "stock":
        raise SafeError("Неизвестная роль сотрудника.")
    return out


def boxes(data, records):
    _validate(records)
    result = {}
    for role in ROLES:
        members = [r for r in records if r["role"] == role]
        if not members:
            continue
        report = _report(data, role)
        for r in members:
            report["access"] = dict(role=role, name=r["name"])
            raw = json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
            result[_selector(r)] = build.seal(gzip.compress(raw, mtime=0), r["password"].encode())
    return result
