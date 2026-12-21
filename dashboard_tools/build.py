"""Package the dashboard. Private inputs stay local. The web build is always sealed."""
import base64
import gzip
import json
import hashlib
import os
import secrets
from datetime import datetime
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

if __package__:
    from .ledger import build as ledger
else:
    from ledger import build as ledger

ROOT = Path(__file__).resolve().parents[1]
APP, WORK = ROOT / "app", ROOT / "work"
VAULT = ROOT / "private"
ROUNDS = 600000
CONTEXT = b"mimale-dashboard-v1"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def readlines(path):
    with path.open(encoding="utf-8-sig") as file:
        for line in file:
            if line.strip():
                yield json.loads(line)


def dataset():
    data = ledger(ROOT)
    d = read(WORK / "prepared.json")
    data.update({k: d[k] for k in ("wh", "flow", "detail", "campaigns", "placements", "review", "ozorders")})
    data["penaltyReasons"] = d["w"]["penalties"]
    data["baseline"] = d["w"]["months"][-1]["month"] + "-18"
    keys = "m id n t unit actual fbs fbo stock days parent size model archive".split()
    data["items"] = [{k: x.get(k) for k in keys} for x in d["items"]]
    lookup = {(x["m"], x["id"]): x for x in data["items"]}
    prices = read(WORK / "prices.json")
    edits = read(WORK / "verified_prices.json")
    unknown = set(edits["items"])
    for row in prices["rows"]:
        for name in ("current", "lowResult", "adverse", "proposed", "site", "realized"):
            row.pop(name, None)
        if row["n"] in edits["items"]:
            unknown.remove(row["n"])
            row["previous"] = [row["seller"], row["limit"]]
            row["seller"], row["limit"] = edits["items"][row["n"]]
        if not (0 < row["limit"] <= row["seller"]):
            raise ValueError("Проверьте цену и ограничение в verified_prices.json")
    if unknown:
        raise ValueError("В изменениях есть неизвестные артикулы")
    prices.update(date=edits["date"], rate=.48, stressRate=.46)
    data["prices"] = prices
    extra = data["extra"]
    wb, oz = (ROOT / "data" / m / extra[s] for m, s in (("WB", "wbSource"), ("Ozon", "ozonSource")))
    data["stockDates"] = {m: datetime.strptime(path.name[:8], "%Y%m%d").date().isoformat()
                          for m, path in (("WB", wb), ("Ozon", oz))}
    data["inventoryDate"] = "2026-12-19"
    data["costWeek"] = "28 / 2026"
    for r in readlines(wb / "wb_stock.jsonl"):
        item = lookup.get(("WB", str(r["nmId"])))
        if item is not None:
            a = r["stocks"]
            item.update(fbo=a["wb"], fbs=a["mp"], stock=a["wb"] + a["mp"])
    for r in readlines(oz / "ozon_catalog.jsonl"):
        item = lookup.get(("Ozon", str(r["sku"])))
        if item is not None:
            avail = r["stocks"]
            fbo, fbs = (sum(x["present"] for x in avail if x["source"] == key)
                        for key in ("fbo", "fbs"))
            item.update(fbo=fbo if avail else None, fbs=fbs if avail else None,
                        stock=fbo + fbs if avail else None, archive=r["is_archived"])
    overrides = WORK / "unit_overrides.json"
    if overrides.exists():
        for key, value in read(overrides).items():
            market, sku = key.split(":")
            if not isinstance(value, (int, float)) or not 0 < value < 10000000:
                raise ValueError("Проверьте себестоимость в unit_overrides.json")
            lookup[market, sku]["unit"] = value
    for offer in prices["rows"]:
        matched = lookup.get(("Ozon", str(offer["id"])))
        if matched and matched["unit"]:
            offer["unit"] = matched["unit"]
    for row in data["rows"]:
        day, market, sku, sold, returned = row[:5]
        if not sku:
            continue
        if (market, sku) not in lookup:
            raise ValueError(f"Обновите справочник товаров для {market} {sku}")
        if (sold or returned) and not lookup[market, sku]["unit"]:
            raise ValueError(f"Нужна себестоимость {market} {sku} в work/unit_overrides.json")
    for x in ("wbSource", "ozonSource"):
        extra.pop(x)
    return data


def b64(raw):
    return base64.b64encode(raw).decode("ascii")


def passphrase():
    path = VAULT / "password.txt"
    VAULT.mkdir(exist_ok=True)
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    if not path.exists():
        if (ROOT / "docs" / "index.html").exists():
            raise ValueError("Нет private/password.txt. Восстановите пароль из резервной копии.")
        secret = "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(5))
        with path.open("x", encoding="ascii") as f:
            f.write(secret + "\n")
    secret = path.read_text(encoding="utf-8-sig").strip()
    if len(secret) < 24:
        raise ValueError("Слишком короткий пароль")
    return secret.encode()


def seal(payload, secret):
    salt, iv = os.urandom(16), os.urandom(12)
    key = hashlib.pbkdf2_hmac("sha256", secret, salt, ROUNDS, dklen=32)
    aes = AESGCM(key)
    ciphertext = aes.encrypt(iv, payload, CONTEXT)
    if aes.decrypt(iv, ciphertext, CONTEXT) != payload:
        raise ValueError("Проверка зашифрованного файла не прошла")
    return dict(cipher=b64(ciphertext), salt=b64(salt), iv=b64(iv), rounds=ROUNDS)


def asset(name):
    return (APP / name).read_text(encoding="utf-8").replace("\r\n", "\n")


def html(bundle):
    parts = ("icons.js", "dashboard.js", "summary.js", "catalog.js", "inventory.js", "marketing.js",
             "settings.js", "staff.js", "boot.js")
    script = "'use strict';\nconst payload=" + json.dumps(bundle) + ";\n"
    script += "\n".join(asset(k) for k in parts)
    if "</script" in script.lower():
        raise ValueError("Встроенный скрипт содержит закрывающий тег")
    digest = b64(hashlib.sha256(script.encode()).digest())
    css = "\n".join(asset(k) for k in ("style.css", "settings.css", "staff.css"))
    for subset in ("latin", "cyrillic"):
        face = (APP / f"manrope-{subset}.woff2").read_bytes()
        css = css.replace(f"@@{subset}@@", b64(face))
    logo = b64((APP / "mimale-baby.png").read_bytes())
    qr = b64((APP / "open-mobile.png").read_bytes())
    return (asset("template.html").replace("@@HASH@@", digest)
            .replace("@@LOGO@@", logo).replace("@@CSS@@", css)
            .replace("@@QR@@", qr)
            .replace("@@SCRIPT@@", script))


def save(path, text):
    path.parent.mkdir(exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(text.encode("utf-8"))
    os.replace(temp, path)


def encrypted(data, payload, secret, members=None):
    if __package__:
        from . import accounts
    else:
        import sys
        sys.path.insert(0, str(ROOT))
        from dashboard_tools import accounts
    box = seal(payload, secret)
    if members is None:
        members = accounts.read()
    if members:
        box["members"] = accounts.boxes(data, members)
    return html(box)


def main():
    data = dataset()
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    payload = gzip.compress(raw, mtime=0)
    secret = passphrase()
    hosted = encrypted(data, payload, secret)
    if secret.decode() in hosted or '"plain":' in hosted:
        raise ValueError("Отмена публикации. Обнаружены локальные данные")
    local = html({"plain": b64(payload)})
    save(ROOT / "Mimale_Dashboard.html", local)
    save(ROOT / "docs" / "index.html", hosted)
    print("Готово.", data["start"], "—", data["end"], "·", len(data["rows"]), "строк.")
    for warning in data["extra"]["warnings"]:
        print(warning)


if __name__ == "__main__":
    main()
