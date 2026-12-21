"""Local, interactive update. Never stage credential or plaintext files."""
import os
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from dashboard_tools.build import ROOT, main, ledger


def run(*args, capture=False):
    return subprocess.run(args, cwd=ROOT, check=True, text=True, capture_output=capture)


def update():
    os.chdir(ROOT)
    run(sys.executable, "-X", "utf8", "refresh_mimale.py")
    report = ledger(ROOT)
    win = tk.Tk()
    win.withdraw()
    notes = "\n".join(report["extra"]["warnings"])
    if notes:
        messagebox.showwarning("Проверьте выгрузки", notes + "\nПубликация приостановлена. Проверьте загрузку обеих площадок.")
        return
    if not messagebox.askyesno("Собрать отчёт?", f"Финансы по {report['end']}.\nОбновить локальный отчёт? Даты цен, инвентаризации и маркетинга останутся прежними."):
        return
    main()
    os.startfile(str(ROOT / "Mimale_Dashboard.html"))
    if not messagebox.askyesno("Опубликовать на GitHub Pages?", "Проверьте локальный отчёт. Отправить его зашифрованную версию на сайт Mimale Baby?"):
        return
    remote = run("git", "remote", "get-url", "--push", "origin", capture=True).stdout.strip()
    if remote != "https://github.com/valeriches-gif/mimale-dashboard.git":
        raise RuntimeError("Проверьте адрес хранилища GitHub")
    if run("git", "branch", "--show-current", capture=True).stdout.strip() != "main":
        raise RuntimeError("Нужна ветка main")
    run("git", "fetch", "origin", "main")
    if run("git", "rev-parse", "HEAD", capture=True).stdout != run("git", "rev-parse", "origin/main", capture=True).stdout:
        raise RuntimeError("Ветки расходятся. Сначала проверьте историю изменений.")
    run("git", "add", "--", "docs/index.html")
    run("git", "-c", "user.name=Mimale Dashboard", "-c", "user.email=valeriches-gif@users.noreply.github.com",
        "commit", "--only", "-m", "Update encrypted snapshot", "--", "docs/index.html")
    run("git", "push", "origin", "main")
    messagebox.showinfo("Готово", "Зашифрованный файл отправлен. GitHub обновит страницу после сборки.")


if __name__ == "__main__":
    try:
        update()
    except Exception as exc:
        messagebox.showerror("Обновление не завершено", str(exc))
        sys.exit(1)
