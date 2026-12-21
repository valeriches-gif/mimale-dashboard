"""Connect the two seller accounts locally, then run one dashboard update."""
from datetime import datetime, timedelta
from queue import Empty, Queue
from threading import Event, Thread
import tkinter as tk
from tkinter import ttk
import webbrowser

from access import MSK, OZ, Reader, SafeError, normalized
from connect import LINKS
from dashboard_tools import vault
from ozon_read import INFO
from wb_read import FUNNEL


def verify_accounts(wb, client, ozon, report, log):
    """Confirm read-only permissions and match both accounts against the prior report."""
    for market, key in (("WB", wb), ("Ozon", ozon)):
        if not (key.isascii() and key.isprintable() and " " not in key and len(key) >= 12):
            raise SafeError(f"{market}. Вставьте ключ целиком, без пробелов.")
    if not (client.isascii() and client.isdigit()):
        raise SafeError("В поле Client ID вставьте цифры из настроек Ozon.")

    log("Проверяю права и артикулы Wildberries…")
    api = Reader("WB", wb, "", lambda _: None, Event())
    try:
        api.verify()
        if api.issues:
            raise SafeError("WB. " + " ".join(api.issues))
        ids = {int(row["id"]) for row in report["items"] if row["m"] == "WB"}
        yesterday = str(datetime.now(MSK).date() - timedelta(days=1))
        result = api.call(FUNNEL, {"selectedPeriod": {"start": yesterday, "end": yesterday},
                                   "nmIds": sorted(ids)[:1000], "skipDeletedNm": False,
                                   "offset": 0, "limit": 1000})
        products = (result or {}).get("data", {}).get("products", [])
        if not any(int(p["product"]["nmId"]) in ids and api.brand(p["product"]["brandName"])
                   for p in products):
            raise SafeError("В этом кабинете WB нет знакомых артикулов Mimale Baby. Проверьте токен.")
    finally:
        api.headers.clear()

    log("Проверяю роль и товары Ozon…")
    api = Reader("Ozon", ozon, client, lambda _: None, Event())
    try:
        roles = api.call(OZ + "/v1/roles", {}).get("roles", [])
        names = {normalized(r.get("name", r.get("role", "")) if isinstance(r, dict) else r)
                 for r in roles}
        if names != {"adminreadonly"}:
            raise SafeError("Ozon. Создайте ключ с одной ролью Admin read only.")
        expected = {(str(row["route"]), str(row["id"])) for row in report["prices"]["rows"]
                    if str(row.get("route")).isdigit()}
        if not expected:
            raise SafeError("В предыдущем отчёте нет карточек для сверки Ozon.")
        result = api.call(INFO, {"product_id": sorted({pid for pid, _ in expected})[:500]})
        if not any((str(p["id"]), str(p["sku"])) in expected for p in result["items"]):
            raise SafeError("Проверьте Client ID и ключ Ozon. Артикулы не совпали с отчётом.")
    finally:
        api.headers.clear()


def worker(wb, client, ozon, events):
    # No Tk calls here. Closing the window must not kill a running publication.
    def log(text):
        events.put(("progress", str(text)))

    saved = False
    try:
        if not wb or not ozon:
            old_wb, old_client, old_key = vault.load()
            if not ozon and old_client != client:
                raise SafeError("Введите новый ключ Ozon для изменённого Client ID.")
            wb, ozon = wb or old_wb, ozon or old_key
        from dashboard_tools.snapshot import open_report
        verify_accounts(wb, client, ozon, open_report(), log)
        vault.save(wb, client, ozon)
        saved = True
        events.put(("saved", "Ключи сохранены. Обновляю данные обеих площадок…"))
        from daily import run
        run(force=True, log=log)
    except Exception as exc:
        message = str(exc) if isinstance(exc, SafeError) else "Проверьте подключение и файлы проекта."
        events.put(("error", ("Ключи сохранены. " if saved else "") + message))
    else:
        events.put(("done", "Обновление завершено. Можно закрыть окно."))


def initial_client():
    if vault.FILE.exists():
        try:
            return vault.load()[1], True
        except SafeError:
            pass
    try:
        value = vault.FILE.with_name("client_id.txt").read_text(encoding="utf-8-sig").strip()
        if value.isascii() and value.isdigit():
            return value, False
    except (OSError, UnicodeError):
        pass
    return "", False


def window():
    app = tk.Tk()
    app.title("Mimale Baby   ·   Автообновление")
    bg, ink, muted, accent = "#F7F1E8", "#49372C", "#705C50", "#814D38"
    app.configure(bg=bg, padx=20, pady=14)
    client, connected = initial_client()
    events = Queue()
    busy = False
    width = min(660, app.winfo_screenwidth() - 112)

    def label(parent, text, size=10, color=muted, bold=False, **kw):
        face = "Segoe UI Semibold" if bold else "Segoe UI"
        return tk.Label(parent, text=text, fg=color, bg=parent["bg"], anchor="w", justify="left",
                        font=(face, size), wraplength=width - 30, **kw)

    header = tk.Frame(app, bg=bg)
    header.pack(fill="x", pady=(0, 7))
    logo = vault.FILE.parents[1] / "app" / "mimale-baby.png"
    app.logo = tk.PhotoImage(file=str(logo)).subsample(2)
    tk.Label(header, image=app.logo, bg=bg).pack(side="left")
    label(header, "Ежедневно в 08:00 МСК", 12, ink, True).pack(side="right", padx=12)

    def card(market, title, help_text):
        frame = tk.Frame(app, bg="white", padx=15, pady=10)
        frame.pack(fill="x", pady=4)
        line = tk.Frame(frame, bg="white")
        line.pack(fill="x")
        label(line, title, 13, ink, True).pack(side="left")
        tk.Button(line, text="Настройки API  ↗", command=lambda: webbrowser.open(LINKS[market]),
                  relief="flat", fg=accent, bg="white", cursor="hand2",
                  font=("Segoe UI Semibold", 10)).pack(side="right")
        label(frame, help_text).pack(fill="x", pady=(2, 5))
        return frame

    def field(frame, name, secret=True):
        row = tk.Frame(frame, bg="white")
        row.pack(fill="x", pady=3)
        label(row, name, 10, ink, True, width=13).pack(side="left")
        box = ttk.Entry(row, font=("Segoe UI", 11), show="●" if secret else "",
                        exportselection=False, width=22)
        box.pack(side="left", fill="x", expand=True, ipady=4)

        def paste(event=None):
            # Ctrl+V also works with the Russian keyboard layout.
            if event is not None and event.keycode != 86:
                return
            if not busy:
                box.selection_range(0, "end")
                box.event_generate("<<Paste>>")
                box.focus_set()
            return "break"

        box.bind("<Control-KeyPress>", paste)
        tk.Button(row, text="Вставить", command=paste, fg=accent, bg=bg, cursor="hand2",
                  font=("Segoe UI", 10), relief="flat", padx=10).pack(side="right", padx=(8, 0))
        return box

    first = card("WB", "1. Wildberries", "Персональный токен, «Только чтение». Выберите «Финансы», "
                 "«Аналитика», «Продвижение» и «Вопросы и отзывы».")
    token = field(first, "Токен WB")
    second = card("Ozon", "2. Ozon Seller", "В Seller API создайте ключ с одной ролью Admin read only.")
    account = field(second, "Client ID", False)
    account.insert(0, client)
    key = field(second, "Ключ Ozon")
    label(app, "Windows защитит ключи в вашем профиле. На GitHub отправляется только зашифрованный отчёт.",
          9).pack(fill="x", pady=6)
    status = label(app, "", height=3)
    bar = ttk.Progressbar(app, mode="indeterminate", length=width)

    def start():
        nonlocal busy
        if busy:
            return
        values = tuple(box.get().strip() for box in (token, account, key))
        if not values[1] or (not connected and not all(values)):
            status.configure(text="Заполните все три поля.", fg=accent)
            return
        busy = True
        for field_box in (token, account, key):
            field_box.configure(state="disabled")
        action.configure(text="Идёт обновление…", state="disabled")
        status.configure(text="Проверяю подключение…", fg=ink)
        bar.start(25)
        Thread(target=worker, args=(*values, events), daemon=False).start()

    def poll():
        nonlocal busy, connected
        try:
            while True:
                state, text = events.get_nowait()
                if state == "saved":
                    connected = True
                    for box in (token, key):
                        box.configure(state="normal")
                        box.delete(0, "end")
                        box.configure(state="disabled")
                if state in ("done", "error"):
                    busy = False
                    if app.state() == "withdrawn":
                        app.destroy()
                        return
                    bar.stop()
                    action.configure(text="Обновить сейчас" if connected else "Проверить и подключить",
                                     state="normal")
                    for box in (token, account, key):
                        box.configure(state="normal")
                status.configure(text=text, fg="#A23224" if state == "error" else ink)
        except Empty:
            pass
        app.after(180, poll)

    action = tk.Button(app, text="Обновить сейчас" if connected else "Проверить и подключить",
                       command=start, fg="white", bg=accent, relief="flat", cursor="hand2",
                       font=("Segoe UI Semibold", 11), pady=8)
    action.pack(fill="x")
    bar.pack(fill="x", pady=(6, 0))
    status.pack(fill="x")
    status.configure(text="Ключи уже сохранены. Чтобы заменить один из них, вставьте его в нужное поле."
                     if connected else "Вставьте ключи и нажмите «Проверить и подключить».")
    app.bind("<Return>", lambda _: start())
    # Keep Python alive for the collector's thread pool even when the owner
    # closes the window during credential verification.
    app.protocol("WM_DELETE_WINDOW", lambda: app.withdraw() if busy else app.destroy())
    app.after(180, poll)
    app.update_idletasks()
    app.lift()
    app.attributes("-topmost", True)
    app.after(1200, lambda: app.attributes("-topmost", False))
    (action if connected else token).focus_set()
    return app


if __name__ == "__main__":
    window().mainloop()
