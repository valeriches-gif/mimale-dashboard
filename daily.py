"""Unattended daily update in the owner's Windows profile. Only reads seller APIs."""
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import json

from access import MSK, SafeError
from dashboard_tools import build, collector, marketing, publish, snapshot, vault
from dashboard_tools.ledger import InvalidExport

STATUS = build.VAULT / "daily-status.txt"


def now():
    return datetime.now(MSK)


def status(text):
    build.save(STATUS, f"{now():%d.%m.%Y %H:%M} МСК\n{text}\n")


@contextmanager
def locked():
    import msvcrt
    with (build.VAULT / "daily.lock").open("a+b") as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise SafeError("Загрузка уже запущена. Дождитесь окончания.") from None
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def refresh(data, end, credentials, temp, log):
    first = snapshot.window(data, end)
    log(f"Сверяю обе площадки с {first:%d.%m.%Y} по {end:%d.%m.%Y}.")
    fresh, wb, oz = collector.collect(temp, first, end, *credentials, log)
    snapshot.merge(data, fresh, end)
    path = build.WORK / "unit_overrides.json"
    snapshot.inventory(data, wb, oz, str(now().date()), build.read(path) if path.exists() else {})
    marketing.update(data, wb, oz, credentials[0], log)
    data["updatedAt"] = now().isoformat(timespec="minutes")


def run(force=False, log=print):
    build.VAULT.mkdir(exist_ok=True)
    when = now()
    end = when.date() - timedelta(days=1)
    if not force and when.hour < 8:
        return
    with locked():
        try:
            if not vault.ready():
                status("Ожидается подключение обеих площадок. Проверьте раздел «Настройки».")
                if not force:
                    return
            log("Проверяю доступ к сайту…")
            head = publish.check()
            data = snapshot.open_report()
            if not force and data.get("updatedAt") and data["end"] >= str(end):
                status(f"Отчёт по {end:%d.%m.%Y} уже опубликован.")
                return
            if data["end"] > str(end):
                raise SafeError("Дата компьютера раньше последней выгрузки.")
            credentials = vault.load()
            status("Идёт сверка WB и Ozon.")
            secret = build.passphrase()
            with TemporaryDirectory(dir=build.VAULT, prefix="daily-") as folder:
                refresh(data, end, credentials, Path(folder), log)
                log("Проверяю полноту и шифрую отчёт…")
                hosted, local = snapshot.render(data, secret)
                if any(v in hosted for v in (credentials[0], credentials[2])):
                    raise SafeError("Проверка итогового файла не пройдена.")
                test = Path(folder) / "check.html"
                build.save(test, hosted)
                if snapshot.open_report(test, secret) != json.loads(json.dumps(data, allow_nan=False)):
                    raise SafeError("Проверка сохранённого отчёта не пройдена.")
            log("Отправляю зашифрованный отчёт на сайт…")
            publish.publish(hosted, head)
            (build.VAULT / "team-pending.txt").unlink(missing_ok=True)
            build.save(build.ROOT / "Mimale_Dashboard.html", local)
            text = f"Опубликованы финансы по {end:%d.%m.%Y}. Обновление страницы занимает несколько минут."
            status(text + "\n" + "\n".join(data["extra"]["warnings"]))
            log(text)
        except (SafeError, InvalidExport) as exc:
            status(str(exc))
            raise SafeError(str(exc)) from None
        except Exception as exc:
            msg = "Обновление не завершено. Проверьте выгрузки. Код ошибки — " + type(exc).__name__
            status(msg)
            raise SafeError(msg) from None


if __name__ == "__main__":
    try:
        run(log=lambda _: None)
    except SafeError:
        sys.exit(1)
