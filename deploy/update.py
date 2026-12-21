"""Root-owned deployment policy. Never run repository code as the updater."""
import fcntl
import filecmp
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler

ROOT = Path("/opt/multilingo-web")
CACHE = Path("/var/lib/multilingo-sync")
RELEASES = ROOT / "releases"
LIVE = ROOT / "current"
SERVICE = "multilingo-web.service"
REV = re.compile("[0-9a-f]{40}")
PYTHON = ROOT / "venv/bin/python"
LOCAL = build_opener(ProxyHandler({}))
SITE_ENV = Path("/etc/multilingo-web/site.env")


def run(*args):
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL)


def isolated(props, *cmd):
    args = ["systemd-run", "--quiet", "--collect", "--wait", "--pipe"]
    for prop in ["PrivateTmp=yes", "ProtectHome=yes", "PrivateDevices=yes",
                 "NoNewPrivileges=yes", "ProtectSystem=strict", "ProtectProc=invisible",
                 "ProtectKernelTunables=yes", "ProtectKernelModules=yes", "ProtectControlGroups=yes",
                 "CapabilityBoundingSet=", "LimitCORE=0", "TasksMax=64", "CPUQuota=85%", *props]:
        args.extend(["-p", prop])
    run(*args, *cmd)


def download(checked):
    isolated(["User=mlwebfetch", f"ReadWritePaths={CACHE}", "RuntimeMaxSec=620",
              "MemoryMax=400M"], "/usr/bin/python3", "-I", "-B", ROOT / "fetch_site.py",
             CACHE, checked)


def snapshot(dest):
    source = CACHE / "candidate"
    if not stat.S_ISDIR(source.lstat().st_mode):
        raise RuntimeError("no release")
    for path in source.rglob("*"):
        mode = path.lstat().st_mode
        if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
            raise RuntimeError("invalid file")
    shutil.copytree(source, dest, dirs_exist_ok=True, symlinks=True, copy_function=shutil.copyfile)
    for path in dest.rglob("*"):
        if path.is_symlink():
            raise RuntimeError("linked file")
        path.chmod(0o755 if path.is_dir() else 0o644)
    dest.chmod(0o755)
    (dest / "Audio/audio").mkdir(exist_ok=True)
    static = dest / "web_demo/static"
    # Change only the hosted copy. Keep the local demo's description accurate.
    script = static / "src/speaking.js"
    script.write_text(script.read_text().replace(
        "Речь распознаётся на этом компьютере.", "Максимальная длина записи — 2 минуты."))
    page = static / "speaking.html"
    anchor = '<div class="record">'
    notice = "<p>После остановки запись отправится на учебный сервер для распознавания. " \
             "Не называй личные данные. Говори до двух минут.</p>"
    html = page.read_text()
    if anchor not in html:
        raise RuntimeError("check voice notice before publishing")
    page.write_text(html.replace(anchor, notice + "\n        " + anchor, 1))


def test(dest):
    # Pass one boolean to the test process. Never source site.env.
    enabled = SITE_ENV.is_file() and "MULTILINGO_AUTH_ENABLED=1" in SITE_ENV.read_text().splitlines()
    props = ["DynamicUser=yes", "PrivateNetwork=yes", "MemoryMax=450M", "RuntimeMaxSec=90",
             "RestrictAddressFamilies=AF_UNIX AF_INET", f"WorkingDirectory={dest}/web_demo",
             "InaccessiblePaths=-/etc/multilingo-web -/var/lib/multilingo-web -/var/lib/private",
             "Environment=OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 "
             f"MULTILINGO_AUTH_ENABLED={int(enabled)} MULTILINGO_DB_PATH=/tmp/test.sqlite3"]
    isolated(props, PYTHON, "-B", "-m", "unittest", "discover", "-q")
    # The guest dictionary accepts only the web service UID on its Unix socket.
    # Run unit tests separately as above, without access to the worker.
    if (dest / "web_demo/dictionary_service.py").is_file() and (ROOT / "live-sections.patch").is_file():
        props = [*props, "User=multilingo-web",
                 "Environment=MULTILINGO_WORDS_SOCKET=/run/multilingo-words/words.sock"]
    isolated(props, PYTHON, "-I", "-B", ROOT / "host.py", "--check")
    if enabled:
        (dest / ".auth-enabled").touch(exist_ok=False)


def activate(revision):
    link = ROOT / "next"
    link.unlink(missing_ok=True)
    link.symlink_to(RELEASES / revision)
    link.replace(LIVE)
    run("systemctl", "restart", SERVICE)
    accounts = (LIVE / ".auth-enabled").is_file()
    for _ in range(30):
        time.sleep(0.5)
        try:
            with LOCAL.open("http://127.0.0.1:8080/healthz", timeout=2) as res:
                health = json.load(res)
                if health["revision"] != revision or health["accounts"] != accounts:
                    continue
            if accounts:
                # The public service must reject an anonymous session probe.
                try:
                    LOCAL.open("http://127.0.0.1:8080/api/auth/session", timeout=2).close()
                except HTTPError as exc:
                    exc.close()
                    if exc.code == 401:
                        return
                continue
            with LOCAL.open("http://127.0.0.1:8080/api/lesson", timeout=2) as res:
                if res.status == 200 and json.load(res):
                    return
        except (OSError, ValueError, KeyError):
            pass
    raise RuntimeError("health check failed")


def identical(a, b):
    # A merge for another part of the project need not clear the demo sessions.
    def names(folder):
        return {p.relative_to(folder) for p in folder.rglob("*")
                if p.is_file() and p != folder / ".auth-enabled" and p.suffix.lower() != ".md"}
    paths = names(a)
    return paths == names(b) and all(filecmp.cmp(a / p, b / p, shallow=False) for p in paths)


def deploy(active, revision):
    target = RELEASES / revision
    with tempfile.TemporaryDirectory(dir=RELEASES) as tmp:
        snapshot(Path(tmp))
        if active and identical(Path(tmp), RELEASES / active):
            print("No changes to the site", flush=True)
            return
        test(Path(tmp))
        if target.exists():
            shutil.rmtree(target)
        Path(tmp).rename(target)
    try:
        activate(revision)
    except Exception:
        if active:
            print("Restoring", active, flush=True)
            activate(active)
            # Do not keep restarting a working site with the same bad revision.
            (ROOT / "checked").write_text(f"{active} {revision}")
        else:
            LIVE.unlink(missing_ok=True)
            run("systemctl", "stop", SERVICE)
        raise
    print("Live", revision, flush=True)
    for path in RELEASES.iterdir():
        if REV.fullmatch(path.name) and path.name not in {revision, active}:
            shutil.rmtree(path)


def main():
    active = LIVE.resolve(strict=True).name if LIVE.is_symlink() else ""
    if active and not REV.fullmatch(active):
        raise RuntimeError("invalid live revision")
    last = ROOT / "checked"
    pair = last.read_text().split() if last.exists() else []
    checked = pair[1] if len(pair) == 2 and pair[0] == active else active
    download(checked)
    lock = os.open(CACHE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    marker = CACHE / "ready"
    if not marker.exists():
        return
    if not stat.S_ISREG(marker.lstat().st_mode):
        raise RuntimeError("invalid marker")
    revision = marker.read_text("ascii").strip()
    if not REV.fullmatch(revision):
        raise RuntimeError("invalid revision")
    if revision != active:
        print("Checking", revision, flush=True)
        deploy(active, revision)
    last.write_text(f"{LIVE.resolve(strict=True).name} {revision}")


if __name__ == "__main__":
    os.umask(0o022)
    main()
