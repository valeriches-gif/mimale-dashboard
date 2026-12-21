"""Окно запуска на Windows. У каждой площадки своя задача и своя папка данных."""
from queue import Queue, Empty
from threading import Event, Thread
import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser
import sys

from access import Reader, SafeError, Cancelled, START, END, DATA, reason
import audience
import ozon_read
import wb_read
import summary

LINKS = {"Ozon": "https://seller.ozon.ru/app/settings/api-keys",
         "WB": "https://seller.wildberries.ru/api-integrations"}


def export(market, key, client, display, stop, root=DATA, choose_products=None, *, end=END):
    if not key.isascii() or not key.isprintable() or " " in key or len(key) < 12:
        raise SafeError("Вставьте ключ целиком, без пробелов.")
    if market == "Ozon" and not (client.isascii() and client.isdigit()):
        raise SafeError("Client ID из раздела Seller API должен содержать только цифры.")
    api = Reader(market, key, client, display, stop, root, end=end)
    api.choose_products = choose_products
    try:
        display("Проверяю доступ…")
        api.verify()
        api.report("running")
        ids = (wb_read if market == "WB" else ozon_read).collect(api, START, api.end)
        if not ids:
            if api.errors:
                api.report("error")
                return "Доступ подтверждён. " + api.errors[0]
            api.report("no_matches")
            return "Доступ подтверждён. Для выгрузки не найдено артикулов Mimale Baby."
        # Историческая сводка сравнивает конкретные даты ноября и декабря 2026 г.
        if api.end == END:
            api.run("Считаю заказы по месяцам…", lambda: summary.build(api))
        api.report("running")
        if market == "WB":
            api.run("Оценки покупателей WB", lambda: audience.wb_reviews(api, ids))
            api.run("Рекламные кампании WB", lambda: audience.wb_ads(api, ids))
        else:
            api.run("Оценки покупателей Ozon", lambda: audience.ozon_reviews(api, ids))
        state = "partial" if api.errors else "finished"
        api.report(state)
        msg = f"Выгрузка завершена. Артикулов — {len(ids)}. "
        if api.errors:
            msg += f"Ошибок — {len(api.errors)}. "
        if api.issues:
            msg += f"Примечаний — {len(api.issues)}."
        return msg
    except Cancelled:
        api.report("cancelled")
        return "Остановлено. Промежуточные файлы оставлены в проекте."
    except Exception as exc:
        if api.folder.exists():
            api.errors.append(reason(exc))
            api.report("error")
        raise
    finally:
        api.headers.clear()


def select_products(parent, rows, done, chosen):
    win = tk.Toplevel(parent)
    win.title("Какие из этих товаров относятся к Mimale Baby?")
    win.transient(parent.winfo_toplevel())
    win.geometry("840x540")
    win.grab_set()
    ttk.Label(win, text="Проверьте товары, у которых Ozon указал другой бренд или оставил поле пустым.",
              font=("Segoe UI Semibold", 11)).pack(anchor="w", padx=14, pady=(14,5))
    ttk.Label(win, text="Нажимайте на строки, чтобы отметить только товары Mimale Baby. Остальные не попадут в выгрузку.").pack(anchor="w", padx=14)
    footer = ttk.Frame(win)
    footer.pack(side="bottom", fill="x", padx=14, pady=14)
    body = ttk.Frame(win)
    body.pack(fill="both", expand=True, padx=14, pady=10)
    tree = ttk.Treeview(body, columns=("mark","brand","offer","name"), show="headings", selectmode="none")
    for col, title, size in zip(tree["columns"], ("Выбор","Бренд","Артикул","Товар"), (60,160,165,400)):
        tree.heading(col, text=title)
        tree.column(col, width=size, stretch=col=="name")
    scroll = ttk.Scrollbar(body, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right",fill="y")
    tree.pack(fill="both",expand=True)
    for pid, row in rows.items():
        tree.insert("", "end", iid=pid, values=("",row["brand"] or "Не указан",
                    row.get("offer_id") or pid, row.get("name") or ""))
    tree.tag_configure("yes", background="#d3f0e2")
    count = tk.StringVar()
    selected = set()
    def redraw():
        for pid in rows:
            tree.set(pid, "mark", "Да" if pid in selected else "")
            tree.item(pid, tags=("yes",) if pid in selected else ())
        count.set(f"Выбрано {len(selected)} из {len(rows)}")
    def toggle(event):
        pid = tree.identify_row(event.y)
        if pid:
            selected.symmetric_difference_update({pid})
            redraw()
    def all_rows():
        if messagebox.askyesno("Подтверждение", "Все товары из этого списка относятся к Mimale Baby?", parent=win):
            selected.update(rows)
            redraw()
    def finish(use):
        if use:
            chosen.update(selected)
        done.set()
        win.destroy()
    tree.bind("<Button-1>", toggle)
    ttk.Button(footer, text="Выбрать все", command=all_rows).pack(side="left")
    ttk.Label(footer, textvariable=count).pack(side="left",padx=14)
    ttk.Button(footer, text="Добавить выбранные", command=lambda: finish(True)).pack(side="right")
    ttk.Button(footer, text="Пропустить список", command=lambda: finish(False)).pack(side="right",padx=8)
    win.protocol("WM_DELETE_WINDOW",lambda:finish(False))
    redraw()
    win.lift()


class Panel:
    def __init__(self, parent, market, column, client="", *, end=END):
        self.market, self.busy = market, False
        self.end = end
        self.events = Queue()
        box = tk.Frame(parent, bg="white", padx=20, pady=17, highlightthickness=1,
                       highlightbackground="#dce4e5")
        box.grid(row=0, column=column, padx=6, sticky="nsew")
        box.grid_columnconfigure(0, weight=1)
        self.box = box

        def label(row, text, font=("Segoe UI", 10), color="#334b55", **kw):
            widget = tk.Label(box, text=text, bg="white", fg=color, justify="left",
                              anchor="w", font=font, **kw)
            widget.grid(row=row, column=0, sticky="ew", pady=3)
            return widget

        def entry(row, secret=True):
            field = ttk.Entry(box, show="●" if secret else "", width=24, font=("Segoe UI", 11))
            field.grid(row=row, column=0, sticky="ew", ipady=4)
            def paste(event):
                if event.keycode == 86:
                    field.event_generate("<<Paste>>")
                    return "break"
            field.bind("<Control-KeyPress>", paste)
            return field

        def button(row, text, action, bg, fg):
            btn = tk.Button(box, text=text, command=action, bg=bg, fg=fg,
                            font=("Segoe UI Semibold", 10), relief="flat", cursor="hand2",
                            activebackground="#d7ece6", activeforeground="#123532", pady=7)
            btn.grid(row=row, column=0, sticky="ew", pady=(8, 4))
            return btn

        oz = market == "Ozon"
        label(0, "Ozon Seller" if oz else "Wildberries", ("Segoe UI Semibold", 15))
        button(1, "Открыть настройки API  ↗", lambda: webbrowser.open(LINKS[market]),
               "#e9f1f3", "#19444b")
        if oz:
            label(2, "Client ID уже заполнен. Вставьте тот же\nключ с ролью Admin read only и нажмите\n«Загрузить из Ozon»." if client else
                  "В разделе Seller API создайте ключ для\nсвоей программы. Выберите одну роль\nAdmin read only.", height=4)
            label(3, "Client ID")
            self.client = entry(4, False)
            self.client.insert(0, client)
            if client:
                self.client.configure(state="readonly")
            label(5, "API-ключ Ozon")
        else:
            label(2, "Создайте персональный токен для своей\nпрограммы. Выберите «Только чтение».",
                  height=4)
            label(3, "Категории доступа")
            label(4, "Финансы, Аналитика, Продвижение,\nВопросы и отзывы", ("Segoe UI Semibold", 10))
            label(5, "Персональный токен WB")
        self.key = entry(6)
        if oz and client:
            self.key.focus_set()
        self.action = button(7, "Загрузить из " + market, self.toggle, "#116957", "#ffffff")
        self.progress = ttk.Progressbar(box, mode="indeterminate")
        self.progress.grid(row=8, column=0, sticky="ew", pady=(8, 0))
        self.status = label(9, "Ожидает подключения", height=3, wraplength=320)
        self.history = []
        self.details = ttk.Button(box, text="Ход выгрузки", command=self.show_notes)
        self.details.grid(row=10, column=0, sticky="w")
        self.box.after(200, self.refresh)

    def toggle(self):
        if self.busy:
            self.stop.set()
            self.action.configure(state="disabled")
            self.status.configure(text="Останавливаю после текущего запроса…")
            return
        client = self.client.get().strip() if self.market == "Ozon" else ""
        key = self.key.get().strip()
        if not key or (self.market == "Ozon" and not client):
            self.status.configure(text="Заполните поля для " + self.market + ".")
            return
        self.key.delete(0, "end")
        self.key.configure(state="disabled")
        if self.market == "Ozon":
            self.client.configure(state="disabled")
        self.busy = True
        self.history.clear()
        self.stop = Event()
        self.action.configure(text="Остановить", bg="#754231")
        self.progress.start(30)
        Thread(target=self.worker, args=(key, client), daemon=True).start()

    def ask_products(self, rows):
        chosen, done = set(), Event()
        self.events.put((None, (rows, done, chosen)))
        while not done.wait(.25):
            if self.stop.is_set():
                raise Cancelled()
        return chosen

    def worker(self, key, client):
        try:
            result = export(self.market, key, client, lambda s: self.events.put((False, s)),
                            self.stop, choose_products=self.ask_products, end=self.end)
        except Exception as exc:
            result = reason(exc)
        self.events.put((True, result))

    def refresh(self):
        try:
            while True:
                final, msg = self.events.get_nowait()
                if final is None:
                    self.status.configure(text="Выберите товары в дополнительном окне.")
                    select_products(self.box, *msg)
                    continue
                self.history.append(msg)
                self.status.configure(text=msg)
                if final:
                    self.busy = False
                    self.progress.stop()
                    self.progress.configure(value=0)
                    self.action.configure(text="Загрузить из " + self.market, state="normal", bg="#116957")
                    self.key.configure(state="normal")
                    if self.market == "Ozon":
                        self.client.configure(state="normal")
        except Empty:
            pass
        self.box.after(200, self.refresh)

    def show_notes(self):
        win = tk.Toplevel(self.box)
        win.title("Ход выгрузки • " + self.market)
        from tkinter.scrolledtext import ScrolledText
        notes = ScrolledText(win, width=72, height=20, wrap="word", font=("Segoe UI", 10))
        notes.pack(fill="both", expand=True)
        notes.insert("end", "\n".join(self.history) or "Ещё нет запросов.")
        notes.see("end")
        notes.configure(state="disabled")


def window(client="", *, end=END):
    app = tk.Tk()
    app.title("Mimale Baby   /   Подключение отчётов   v2")
    bg = "#f3f6f7"
    app.configure(bg=bg, padx=18, pady=12)
    tk.Label(app, text="Mimale Baby    v2", bg=bg, fg="#123532", font=("Segoe UI Semibold", 19)).pack(anchor="w", padx=6)
    tk.Label(app, text=f"{START:%d.%m.%Y} — {end:%d.%m.%Y} включительно, МСК.     Запустите каждую площадку отдельно.",
             bg=bg, fg="#334b55", font=("Segoe UI", 11)).pack(anchor="w", pady=(1, 13), padx=6)
    grid = tk.Frame(app, bg=bg)
    grid.pack(fill="both", expand=True)
    grid.grid_columnconfigure((0, 1), weight=1, uniform="cards", minsize=375)
    grid.grid_rowconfigure(0, weight=1)
    panels = [Panel(grid, m, i, client if m == "Ozon" else "", end=end) for i, m in enumerate(LINKS)]
    tk.Label(app, text="Ключи используются только в памяти на время выгрузки. В папку проекта сохраняются отчёты и статус.\n"
             "Из-за лимитов API выгрузка может занять десятки минут. Оставьте окно открытым.",
             fg="#39505c", font=("Segoe UI", 9), justify="left", bg=bg).pack(anchor="w", padx=6, pady=(10, 0))

    def close():
        if any(p.busy for p in panels):
            if not messagebox.askyesno("Идёт выгрузка", "Прервать загрузку и закрыть окно?"):
                return
            for p in panels:
                if p.busy:
                    p.stop.set()
        app.destroy()

    app.protocol("WM_DELETE_WINDOW", close)
    app.update_idletasks()
    app.minsize(app.winfo_reqwidth(), app.winfo_reqheight())
    return app


if __name__ == "__main__":
    initial = sys.argv[2] if len(sys.argv)==3 and sys.argv[1]=="--client" and sys.argv[2].isdigit() else ""
    window(initial).mainloop()
