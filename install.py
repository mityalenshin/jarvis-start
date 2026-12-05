"""Install the assigned Jarvis release into the selected computer."""
import argparse
import shutil
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from getpass import getpass

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

SITE = "https://jarvis.antonova.site/jarvis-install/v1"
PUBLIC = "https://github.com/mityalenshin/jarvis-start"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def call(action, code, key, **args):
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    signed = dict(action=action, invite=hashlib.sha256(code.encode()).hexdigest(),
                  public=pub, time=int(time.time()), nonce=secrets.token_hex(16), **args)
    message = json.dumps(signed, sort_keys=True, separators=(",", ":")).encode()
    payload = dict(invite=code, signed=signed, signature=key.sign(message).hex())
    request = urllib.request.Request(SITE + "/api/" + action, json.dumps(payload).encode(),
                                     {"Content-Type": "application/json",
                                      "User-Agent": "JarvisInstaller/1.0 (+https://github.com/mityalenshin/jarvis-start)"})
    return urllib.request.build_opener(NoRedirect()).open(request, timeout=120)


@contextmanager
def install_lock(path):
    with path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data)
    os.replace(out.name, path)


def checkout(work, release, code, key):
    version = release["version"]
    archive = work / "kit.tar.gz"
    digest = hashlib.sha256()
    with call("download", code, key, version=version) as src, archive.open("wb") as out:
        while piece := src.read(1024 * 1024):
            digest.update(piece)
            out.write(piece)
    if digest.hexdigest() != release["sha256"]:
        raise ValueError("Контрольная сумма выпуска не совпала. Повтори установку.")
    prefix = "jarvis-life-" + version
    with tarfile.open(archive, "r:gz") as kit:
        for entry in kit.getmembers():
            if "\\" in entry.name or ":" in entry.name:
                raise ValueError("Недопустимый путь в архиве.")
            parts = Path(entry.name).parts
            if not parts or parts[0] != prefix or ".." in parts or not (entry.isfile() or entry.isdir()):
                raise ValueError("Недопустимый путь в архиве.")
        # tarfile's data filter deliberately ignores archived directory modes.
        # The private temporary parent protects the download; its code subtree
        # needs normal directory modes when copied for the server's jarvis user.
        previous_mask = os.umask(0o022)
        try:
            kit.extractall(work, filter="data")
        finally:
            os.umask(previous_mask)
    root = work / prefix
    entries = json.loads((root / "library/catalog.json").read_text(encoding="utf-8"))
    base = [r for r in entries if r["default"] == "base"]
    selected = json.loads((root / "base-selection.json").read_text(encoding="utf-8"))
    delivered = sorted((r["id"], r["name"]) for r in base)
    if delivered != sorted(map(tuple, selected)) or len({r[0] for r in selected}) != 84:
        raise ValueError("Состав выпуска расходится с 84 позициями выбора.")
    for row in base:
        if row.get("path") and not (root / "library" / row["path"] / "SKILL.md").is_file():
            raise ValueError("В выпуске отсутствует методика " + row["name"])
    print(f"Проверен выпуск {version}. Выбрано в базу {len(base)}. По запросу доступны {len(entries)-len(base)} позиций каталога.", flush=True)
    return root


def run(args, state):
    key_path = state / "device.key"
    if not key_path.exists():
        save(key_path, Ed25519PrivateKey.generate().private_bytes(
            serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()))
    key = Ed25519PrivateKey.from_private_bytes(key_path.read_bytes())
    credential = state / "invitation"
    if credential.exists():
        code = credential.read_text(encoding="utf-8-sig").strip()
    else:
        code = (sys.stdin.readline() if args.stdin else getpass("Код приглашения: ")).strip().removeprefix("\ufeff").strip()
    with call("activate", code, key) as response:
        release = json.load(response)
    save(credential, code.encode())
    def report(step):
        with call("report", code, key, step=step, version=release["version"]) as response:
            json.load(response)
    def finish_desktop():
        from finish_plugins import finish
        if not finish(state / "plugins.json")["ready"]:
            report("plugins-error")
            raise SystemExit(3)
    if getattr(args, "finish_plugins", False):
        dest = state / "releases" / release["version"]
        if (dest / ".archive-sha256").read_text() != release["sha256"]:
            raise ValueError("Сначала завершите установку назначенного выпуска.")
        finish_desktop()
        report("accounts-pending")
        return
    with tempfile.TemporaryDirectory() as work:
        root = checkout(Path(work), release, code, key)
        if args.check:
            return
        report("installing")
        try:
            if args.desktop:
                if not (root / "app/native_setup.py").is_file():
                    raise RuntimeError("Приглашению назначен старый выпуск. Нужен выпуск с установкой в профиль Codex.")
                releases = state / "releases"
                releases.mkdir(exist_ok=True)
                dest = releases / release["version"]
                if not dest.exists():
                    with tempfile.TemporaryDirectory(dir=releases) as temp:
                        staged = Path(temp) / "kit"
                        shutil.copytree(root, staged)
                        (staged / ".archive-sha256").write_text(release["sha256"])
                        staged.rename(dest)
                if (dest / ".archive-sha256").read_text() != release["sha256"]:
                    raise ValueError("В папке выпуска уже находится другая версия.")
                subprocess.run([sys.executable, "-X", "utf8", dest / "app/native_setup.py"], check=True)
                finish_desktop()
            else:
                # The root-only invitation state keeps umask 077. Runtime
                # packages must also be readable by the installed jarvis user.
                subprocess.run(["bash", "-c", "umask 022; exec bash install.sh"], cwd=root, check=True)
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError):
            report("setup-error")
            raise
        report("accounts-pending")
    if not args.desktop:
        print("Открой проект «Начать с этой папки» и напиши «Привет».")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stdin", action="store_true", help="Прочитать код из стандартного ввода.")
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--check", action="store_true", help="Активировать и проверить архив без установки.")
    parser.add_argument("--finish-plugins", action="store_true", help="После входа в приложение завершить только плагины, сохранив установленную базу.")
    args = parser.parse_args()
    if args.finish_plugins and (not args.desktop or args.check):
        parser.error("--finish-plugins используется только вместе с --desktop, без --check.")
    if not args.check and not args.desktop:
        osinfo = Path("/etc/os-release").read_text(encoding="utf-8")
        if 'VERSION_ID="24.04"' not in osinfo or "ID=ubuntu" not in osinfo or os.geteuid() != 0:
            parser.exit(1, "Запусти установщик в выделенной Ubuntu 24.04 с sudo.\n")
        if Path("/proc/1/comm").read_text(encoding="utf-8").strip() != "systemd":
            parser.exit(1, "Для запуска служб сначала включи systemd в этой Ubuntu.\n")
    os.umask(0o077)
    state = Path(os.environ.get("JARVIS_TEST_STATE", Path.home() / ".local/state/jarvis-purchase")) if args.check else Path("/var/lib/jarvis-purchase")
    if args.desktop:
        if sys.platform not in {"darwin", "win32"}:
            parser.exit(1, "Выберите локальный Codex на Windows или macOS.\n")
        parent = Path(os.environ["LOCALAPPDATA"]) if os.name == "nt" else Path.home() / "Library/Application Support"
        state = parent / "Jarvis-Life" / "purchase"
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        with install_lock(state / "lock"):
            run(args, state)
    except urllib.error.HTTPError as error:
        if error.code == 403:
            if "application/json" not in error.headers.get("Content-Type", ""):
                parser.exit(1, "Сетевой шлюз службы выдачи отклонил запрос. Это не результат проверки твоего кода; передай ошибку организатору.\n")
            parser.exit(1, "Сервер отклонил код или подпись. Проверь код и время; если код уже активирован на другом устройстве, нужен новый.\n")
        parser.exit(1, f"Служба выдачи вернула HTTP {error.code}. Повтори из того же окружения.\n")


if __name__ == "__main__":
    main()
