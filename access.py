"""Только разрешённые методы чтения. Ключи существуют в памяти одного запуска."""
import base64
import json
import re
import ssl
import time
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

START, END = date(2026, 5, 1), date(2026, 12, 18)
MSK = timezone(timedelta(hours=3))
DATA = Path(__file__).resolve().parent / "data"
OZ = "https://api-seller.ozon.ru"
WB_AD = "https://advert-api.wildberries.ru/api/advert"
WB_FB = "https://feedbacks-api.wildberries.ru/api/v1/feedbacks"
ROUTES = {
    "Ozon": {"POST": {OZ + path for path in (
        "/v1/roles", "/v4/product/info/attributes", "/v3/product/info/list",
        "/v1/description-category/attribute/values/search",
        "/v1/analytics/data", "/v1/finance/accrual/by-day",
        "/v1/finance/accrual/types", "/v2/review/list")}},
    "WB": {"POST": {
        "https://finance-api.wildberries.ru/api/finance/v1/sales-reports/detailed",
        "https://seller-analytics-api.wildberries.ru/api/analytics/v3/sales-funnel/products"},
        "GET": {WB_AD + "/v3/adverts", WB_AD + "/v4/fullstats", WB_FB,
                WB_FB + "/archive", "https://common-api.wildberries.ru/ping"}}
}


class SafeError(Exception):
    """Только фиксированные сообщения, без ответов API, ключей и заголовков."""


class Cancelled(BaseException):
    pass


def normalized(value):
    return re.sub(r"[\W_]+", "", str(value).casefold())


def check_wb(token):
    # Декодирование нужно только для локального предупреждения. Проверку проводит WB.
    try:
        _, payload, _ = token.split(".")
        fields = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        mask = int(fields["s"])
        if int(fields["acc"]) != 3 or fields.get("t"):
            raise SafeError("Нужен персональный токен WB для своей программы.")
        if int(fields["exp"]) <= time.time():
            raise SafeError("Срок токена WB истёк.")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise SafeError("Проверьте, что токен WB вставлен полностью.") from None
    if not mask & (1 << 30):
        raise SafeError("WB разрешает запись. Создайте новый токен «Только чтение».")
    return mask


def reason(exc):
    if isinstance(exc, SafeError):
        return str(exc)
    if isinstance(exc, OSError):
        return "Не удалось записать файл. Проверьте доступ к папке проекта."
    return "Неожиданный формат данных (" + type(exc).__name__ + "). Требуется проверка."


class Reader:
    def __init__(self, market, key, client, display, stop, root=DATA, *, start=START, end=END):
        self.market = market
        self.start, self.end = start, end
        self.display, self.stop = display, stop
        self.folder = root / market / datetime.now(MSK).strftime("%Y%m%d_%H%M%S_%f")
        self.last = {}
        self.counts, self.issues, self.errors = {}, [], []
        self.ctx = ssl.create_default_context()
        self.headers = {"Api-Key": key, "Client-Id": client} if market == "Ozon" else {"Authorization": key}
        self.headers.update({"Content-Type": "application/json", "Accept": "application/json",
                             "User-Agent": "MimaleAudit/1.0"})

    @staticmethod
    def brand(value):
        return normalized(value) == "mimalebaby"

    def note(self, text):
        self.display(str(text))

    def warnings(self, text):
        self.issues.append(str(text))
        self.note(str(text))

    def run(self, label, fn):
        self.note(label)
        try:
            fn()
            return True
        except Exception as exc:
            self.errors.append(label + " • " + reason(exc))
            self.note(self.errors[-1])
            return False

    def save(self, name, rows):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            raise ValueError()
        self.folder.mkdir(parents=True, exist_ok=True)
        target = self.folder / (name + ".jsonl")
        temp = target.with_suffix(".part")
        n = 0
        with temp.open("w", encoding="utf-8") as file:
            for n, row in enumerate(rows, 1):
                line = json.dumps(row, ensure_ascii=False, allow_nan=False)
                for header in ("Api-Key", "Authorization"):
                    if self.headers.get(header) and self.headers[header] in line:
                        raise SafeError("Получен небезопасный ответ. Запись остановлена.")
                file.write(line + "\n")
        temp.replace(target)
        self.counts[name] = n

    def read(self, name):
        target = self.folder / (name + ".jsonl")
        if target.is_file():
            with target.open(encoding="utf-8") as file:
                for line in file:
                    yield json.loads(line)

    def report(self, state):
        self.folder.mkdir(parents=True, exist_ok=True)
        summary = dict(market=self.market, brand="Mimale Baby", start=str(self.start), end=str(self.end),
                       state=state, rows=self.counts, warnings=self.issues, errors=self.errors)
        dest = self.folder / "status.json"
        tmp = dest.with_suffix(".part")
        tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(dest)

    def wait(self, seconds):
        if self.stop.wait(max(0, seconds)):
            raise Cancelled()

    def call(self, url, body=None, *, interval=0):
        route = url.split("?", 1)[0]
        method = "POST" if body is not None else "GET"
        if route not in ROUTES[self.market].get(method, set()):
            raise SafeError("Запрос вне списка разрешённых методов чтения.")
        u = urlsplit(url)
        path = u.path + ("?" + u.query if u.query else "")
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(4):
            self.wait(self.last.get(route, 0) + interval - time.monotonic())
            self.last[route] = time.monotonic()
            conn = HTTPSConnection(u.hostname, timeout=90, context=self.ctx)
            retry = 2 ** (attempt + 1)
            try:
                conn.request(method, path, body=data, headers=self.headers)
                response = conn.getresponse()
                code = response.status
                if code == 204:
                    return None
                if code == 200:
                    return json.loads(response.read())
                if code in (401, 403):
                    raise SafeError(f"HTTP {code}. Проверьте ключ, его права и доступность раздела.")
                if code != 429 and code not in (500, 502, 503, 504):
                    raise SafeError(f"HTTP {code} при чтении {u.path}.")
                hint = response.getheader("Retry-After") or response.getheader("X-Ratelimit-Retry")
                retry = max(retry, int(hint) + 1 if hint and hint.isdigit() else 0)
                error = f"HTTP {code} при чтении {u.path}."
            except ssl.SSLError:
                raise SafeError("Сбой проверки защищённого соединения.") from None
            except (HTTPException, OSError):
                error = "Не удалось установить соединение с " + u.hostname
            finally:
                conn.close()
            if attempt == 3 or retry > 180:
                raise SafeError(error)
            self.note(error + " Повторная попытка…")
            self.wait(retry)

    def verify(self):
        if self.market == "WB":
            mask = check_wb(self.headers["Authorization"])
            ping = self.call("https://common-api.wildberries.ru/ping")
            if str(ping.get("Status") or ping.get("status")).upper() != "OK":
                raise SafeError("WB не подтвердил подключение.")
            for bit, category in ((13, "Финансы"), (2, "Аналитика"), (6, "Продвижение"),
                                  (7, "Вопросы и отзывы")):
                if not mask & (1 << bit):
                    self.warnings("Нет доступа к разделу «" + category + "».")
        else:
            result = self.call(OZ + "/v1/roles", {})
            names = [normalized(r.get("name", r.get("role", "")) if isinstance(r, dict) else r)
                     for r in result.get("roles", [])]
            if not names or not all(n.endswith("readonly") for n in names):
                raise SafeError("Не удалось подтвердить роль Ozon. Выберите только Admin read only.")
        self.note("Подключение подтверждено. Получаю отчёты…")
