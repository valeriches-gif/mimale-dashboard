"""Local Windows credential storage for the interactive user's scheduled job."""
import ctypes as ct
from ctypes import wintypes as wt
from contextlib import contextmanager
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from access import SafeError


FILE = Path(__file__).resolve().parents[1] / "private" / "daily.dpapi"
_writer = Lock()


class _Blob(ct.Structure):
    _fields_ = [("length", wt.DWORD), ("data", ct.POINTER(ct.c_ubyte))]


def _dpapi(raw: bytes, *, encrypt: bool) -> bytes:
    if os.name != "nt":
        raise SafeError("Для этого хранилища ключей нужен профиль Windows.")
    # Load system libraries only. Never use CRYPTPROTECT_LOCAL_MACHINE.
    lib = ct.WinDLL("crypt32.dll", winmode=0x800)
    free = ct.WinDLL("kernel32.dll", winmode=0x800).LocalFree
    free.argtypes, free.restype = [wt.HLOCAL], wt.HLOCAL
    fn = lib.CryptProtectData if encrypt else lib.CryptUnprotectData
    description = wt.LPCWSTR if encrypt else ct.POINTER(wt.LPWSTR)
    ref = ct.POINTER(_Blob)
    fn.argtypes = [ref, description, ref, ct.c_void_p, ct.c_void_p, wt.DWORD, ref]
    fn.restype = wt.BOOL
    buffer = (ct.c_ubyte * len(raw)).from_buffer_copy(raw)
    source, result = _Blob(len(buffer), buffer), _Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN also applies to unattended reads.
        if not fn(ct.byref(source), None, None, None, None, 1, ct.byref(result)):
            raise SafeError("Windows не удалось защитить ключи. Проверьте профиль пользователя."
                            if encrypt else "Войдите под тем же пользователем Windows или введите ключи заново.")
        return ct.string_at(result.data, result.length)
    finally:
        ct.memset(buffer, 0, len(buffer))
        if result.data:
            ct.memset(result.data, 0, result.length)
            free(ct.cast(result.data, wt.HLOCAL))


def _write(accounts: dict) -> None:
    """Replace the last verified credentials only after a successful round trip."""
    if not accounts:
        FILE.unlink(missing_ok=True)
        return
    raw = json.dumps(accounts).encode("ascii")
    protected = _dpapi(raw, encrypt=True)
    if _dpapi(protected, encrypt=False) != raw:
        raise SafeError("Не удалось проверить сохранение ключей в Windows.")
    FILE.parent.mkdir(exist_ok=True)
    stream = NamedTemporaryFile(dir=FILE.parent, suffix=".tmp", delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(protected)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, FILE)
    finally:
        temp.unlink(missing_ok=True)


def accounts() -> dict:
    """Private credential records for local use only. Never return them to a client."""
    try:
        try:
            data = FILE.read_bytes()
        except FileNotFoundError:
            return {}
        values = json.loads(_dpapi(data, encrypt=False))
        # Older installs saved a pair as [wb_token, client_id, ozon_key].
        if (isinstance(values, list) and len(values) == 3
                and all(isinstance(s, str) and s for s in values)):
            return {"WB": {"key": values[0]}, "Ozon": {"client": values[1], "key": values[2]}}
        if isinstance(values, dict) and values and values.keys() <= {"WB", "Ozon"}:
            for name, row in values.items():
                if not isinstance(row, dict) or not isinstance(row.get("key"), str) or not row["key"]:
                    raise ValueError()
                if name == "Ozon" and not isinstance(row.get("client"), str):
                    raise ValueError()
            return values
    except (ValueError, OSError):
        pass
    raise SafeError("Не удалось прочитать подключённые кабинеты в профиле Windows.")


@contextmanager
def _exclusive():
    """Serialize only the short local update, never a network request."""
    try:
        FILE.parent.mkdir(exist_ok=True)
        with _writer, FILE.with_suffix(".dpapi.lock").open("a+b") as lock:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                if os.name == "nt":
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        raise SafeError("Не удалось изменить ключи в профиле Windows. Повторите попытку.") from None


def update(market: str, prior: dict | None, record: dict | None) -> None:
    with _exclusive():
        latest = accounts()
        if latest.get(market) != prior:
            raise SafeError("Подключение уже изменено. Обновите страницу и повторите проверку.")
        if record is None:
            latest.pop(market, None)
        else:
            latest[market] = record
        _write(latest)


def save(wb_token: str, client_id: str, ozon_key: str) -> None:
    """Compatibility with the original paired writer."""
    if not all(isinstance(v, str) and v for v in (wb_token, client_id, ozon_key)):
        raise SafeError("Не заполнены ключи кабинетов.")
    with _exclusive():
        _write({"WB": {"key": wb_token}, "Ozon": {"client": client_id, "key": ozon_key}})


def ready() -> bool:
    return accounts().keys() == {"WB", "Ozon"}


def load() -> tuple[str, str, str]:
    records = accounts()
    if records.keys() != {"WB", "Ozon"}:
        raise SafeError("Откройте настройки и подключите оба кабинета.")
    return records["WB"]["key"], records["Ozon"]["client"], records["Ozon"]["key"]
