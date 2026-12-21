"""Owner controls. Bound to IPv4 loopback only, no static file browsing or HTTP logs."""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import socket
import threading
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from access import SafeError
from dashboard_tools import accounts, build, connections, publish, snapshot, vault
import daily

HOST, PORT = "127.0.0.1", 53217
LOCAL = f"http://{HOST}:{PORT}"
ORIGINS = (LOCAL, "https://valeriches-gif.github.io")
PAGE = build.ROOT / "docs" / "index.html"
PENDING = build.VAULT / "team-pending.txt"
PREFIX = b"mimale-settings-v1:"
REQUEST = b"mimale-settings-request-v1"
RESPONSE = b"mimale-settings-response-v1"
TASK = threading.Lock()
LIVE = {"running": False, "step": ""}


def state():
    try:
        last = daily.STATUS.read_text(encoding="utf-8").strip()[:650]
    except OSError:
        last = ""
    return dict(connections=connections.status(), team=accounts.public(accounts.read()),
                pending=PENDING.exists(), job={**LIVE, "last": last})


def update_report():
    def log(message):
        LIVE["step"] = str(message)[:240]

    try:
        daily.run(force=True, log=log)
    except SafeError as exc:
        log(exc)
    except Exception:
        log("Ошибка обновления. Проверьте подключения площадок.")
    finally:
        LIVE["running"] = False
        TASK.release()


def change_team(action, values):
    records = accounts.read()
    new_password = None
    if action != "publish":
        records, new_password = accounts.change(records, action, id=values.get("id", ""),
                                                name=values.get("name", ""), role=values.get("role", ""))
        # Preserve a new credential for the owner even when publication has to be retried.
        build.save(PENDING, "pending")
        accounts.save(records)
    error = ""
    try:
        head = publish.check()
        data = snapshot.open_report()
        hosted, _ = snapshot.render(data, build.passphrase(), members=records)
        if any(r["password"] in hosted for r in records):
            raise SafeError("Не пройдена проверка публикации.")
        publish.publish(hosted, head)
        PENDING.unlink(missing_ok=True)
    except SafeError as exc:
        error = str(exc)
    except Exception:
        error = "Не удалось опубликовать изменения. Повторите публикацию."
    return {**state(), "issued": new_password, "publishError": error}


def handle(values):
    action = values.get("action")
    if action == "status":
        return state()
    if not TASK.acquire(blocking=False):
        raise SafeError("Выполняется другое действие. Дождитесь его завершения.")
    release = True
    try:
        if action == "refresh":
            if not vault.ready():
                raise SafeError("Сначала подключите оба кабинета.")
            LIVE.update(running=True, step="Начинаю сверку…")
            threading.Thread(target=update_report, daemon=False).start()
            release = False
            return state()
        with daily.locked():
            if action in ("connect", "disconnect"):
                market = values.get("market")
                if market not in ("WB", "Ozon"):
                    raise SafeError("Неизвестная площадка.")
                if action == "connect":
                    connections.connect(market, values.get("key", ""), values.get("client", ""))
                else:
                    connections.disconnect(market)
                if connections.status()[market]["connected"]:
                    daily.status("Оба кабинета подключены. Доступна ручная сверка." if vault.ready()
                                 else "Подключён один кабинет. Подключите вторую площадку.")
                else:
                    daily.status("Отключена площадка " + market + ". Автообновление приостановлено.")
                return state()
            if action in ("create", "role", "reset", "delete", "publish"):
                return change_team(action, values)
            raise SafeError("Неизвестное действие.")
    finally:
        if release:
            TASK.release()


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, address=(HOST, PORT)):
        if address[0] != HOST:
            raise ValueError("Loopback only")
        self.pending = {}
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(12)
        super().__init__(address, Handler)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def get_request(self):
        conn, peer = super().get_request()
        conn.settimeout(8)
        return conn, peer

    def process_request(self, request, client_address):
        if self.slots.acquire(False):
            super().process_request(request, client_address)
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def challenge(self):
        salt = build.b64(os.urandom(24))
        with self.lock:
            self.pending = {s: expires for s, expires in self.pending.items() if expires > time.monotonic()}
            if len(self.pending) >= 64:
                raise ValueError()
            self.pending[salt] = time.monotonic() + 90
        return salt

    def invoke(self, box):
        salt = box["salt"]
        with self.lock:
            if self.pending.pop(salt, 0) <= time.monotonic():
                raise ValueError()
        # A fresh, single-use PBKDF2 salt for each command. Independent of report keys.
        key = hashlib.pbkdf2_hmac("sha256", build.passphrase(), PREFIX + base64.b64decode(salt, validate=True),
                                  build.ROUNDS, dklen=32)
        aes = AESGCM(key)
        iv = base64.b64decode(box["iv"], validate=True)
        if len(iv) != 12:
            raise ValueError()
        raw = aes.decrypt(iv, base64.b64decode(box["cipher"], validate=True), REQUEST)
        values = json.loads(raw)
        if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
            raise ValueError()
        try:
            outcome = handle(values)
        except SafeError as exc:
            outcome = dict(error=str(exc))
        except Exception:
            outcome = dict(error="Действие не завершено. Проверьте настройки на компьютере владельца.")
        response_iv = os.urandom(12)
        while response_iv == iv:
            response_iv = os.urandom(12)
        sealed = aes.encrypt(response_iv, json.dumps(outcome, ensure_ascii=False).encode(), RESPONSE)
        return dict(iv=build.b64(response_iv), cipher=build.b64(sealed))

    def handle_error(self, request, client_address):
        # Never include a request or credential in an error log.
        pass


class Handler(BaseHTTPRequestHandler):
    server_version = "Mimale"
    sys_version = ""

    def log_message(self, *args):
        pass

    def allowed(self):
        return (self.headers.get_all("Host") == [f"{HOST}:{self.server.server_port}"]
                and self.client_address[0] == HOST)

    def valid_api(self):
        return (self.allowed() and self.path in ("/challenge", "/settings")
                and len(self.headers.get_all("Origin", [])) == 1 and self.headers["Origin"] in ORIGINS)

    def reply(self, status, value=b"", html=False):
        if not isinstance(value, bytes):
            value = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8" if html else "application/json")
        self.send_header("Content-Length", str(len(value)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if self.valid_api():
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Max-Age", "300")
        self.end_headers()
        if value:
            self.wfile.write(value)

    def do_GET(self):
        if not self.allowed() or self.path.split("?", 1)[0] != "/":
            return self.reply(404)
        self.reply(200, PAGE.read_bytes(), html=True)

    def do_OPTIONS(self):
        self.reply(204 if self.valid_api() else 403)

    def do_POST(self):
        if not self.valid_api() or self.headers.get("Content-Type") != "application/json":
            return self.reply(403)
        try:
            if len(self.headers.get_all("Content-Length", [])) != 1 or self.headers.get("Transfer-Encoding"):
                raise ValueError()
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 32768:
                raise ValueError()
            data = json.loads(self.rfile.read(length))
            if self.path == "/challenge":
                if data != {}:
                    raise ValueError()
                result = {"salt": self.server.challenge()}
            else:
                result = self.server.invoke(data)
        except Exception:
            return self.reply(403)
        self.reply(200, result)


if __name__ == "__main__":
    with LocalServer() as server:
        server.serve_forever()
