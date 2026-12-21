"""Publish one encrypted document from a temporary Git index, never the work tree."""
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from access import SafeError
from .build import ROOT, VAULT

ORIGIN = "https://github.com/valeriches-gif/mimale-dashboard.git"
PAGE = "docs/index.html"


def git(*args, raw=None, env=None):
    cmd = ["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
           "-c", "user.name=Mimale Dashboard", "-c", "user.email=valeriches-gif@users.noreply.github.com",
           *args]
    try:
        job = subprocess.run(cmd, input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             cwd=ROOT, timeout=100, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                             env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1", **(env or {})})
        return job.stdout.decode("utf-8").strip()
    except (subprocess.SubprocessError, OSError):
        raise SafeError("Не удалось выполнить операцию Git. Проверьте сеть и вход в GitHub CLI.") from None


def check():
    if (git("branch", "--show-current") != "main"
            or git("remote", "get-url", "--all", "origin") != ORIGIN
            or git("remote", "get-url", "--push", "--all", "origin") != ORIGIN
            or git("status", "--porcelain", "--untracked-files=no")):
        raise SafeError("Есть локальные изменения или изменён адрес GitHub. Проверьте рабочую папку.")
    git("fetch", "--no-tags", "origin", "main")
    head = git("rev-parse", "HEAD")
    tip = git("rev-parse", "FETCH_HEAD")
    pending = VAULT / "publishing.txt"
    if head != tip:
        # Only recover a previously approved single-file commit created by this program.
        if (pending.is_file() and pending.read_text(encoding="ascii").strip() == tip
                and git("rev-parse", tip + "^") == head
                and git("diff", "--name-only", head, tip) == PAGE):
            git("merge", "--ff-only", tip)
            return tip
        raise SafeError("Ветка GitHub изменилась. Сначала сверьте её с рабочей папкой.")
    return head


def prepare(hosted, head):
    if '"plain":' in hosted or 'const payload={"cipher":' not in hosted:
        raise SafeError("Публикация возможна только для зашифрованного отчёта.")
    with TemporaryDirectory(dir=VAULT) as temp:
        env = {"GIT_INDEX_FILE": str(Path(temp) / "index")}
        git("read-tree", head, env=env)
        blob = git("hash-object", "-w", "--stdin", raw=hosted.encode("utf-8"))
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{PAGE}", env=env)
        tree = git("write-tree", env=env)
        if git("diff", "--name-only", head, tree) != PAGE:
            raise SafeError("Не совпал список файлов публикации.")
        return git("commit-tree", tree, "-p", head, "-m", "Update encrypted snapshot")


def publish(hosted, head):
    if check() != head:
        raise SafeError("Файлы изменились во время сбора. Перезапустите обновление.")
    commit = prepare(hosted, head)
    (VAULT / "publishing.txt").write_text(commit, encoding="ascii")
    git("push", "origin", commit + ":refs/heads/main")
    git("merge", "--ff-only", commit)
    return commit
