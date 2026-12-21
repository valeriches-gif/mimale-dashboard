"""Local Windows credential storage for the interactive user's scheduled job."""
import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from access import SafeError


FILE = Path(__file__).resolve().parents[1] / "private" / "daily.dpapi"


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


def save(wb_token: str, client_id: str, ozon_key: str) -> None:
    """Replace the last verified credentials only after a successful round trip."""
    raw = json.dumps([wb_token, client_id, ozon_key]).encode("ascii")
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


def load() -> tuple[str, str, str]:
    try:
        values = json.loads(_dpapi(FILE.read_bytes(), encrypt=False))
        if (isinstance(values, list) and len(values) == 3
                and all(isinstance(s, str) and s for s in values)):
            return tuple(values)
    except (ValueError, OSError):
        pass
    raise SafeError("Запустите «Настроить автообновление.cmd» и подключите оба кабинета.")
