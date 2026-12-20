"""Fetch only the MultiLingo demo. Never import or execute the fetched code."""
import ctypes
import fcntl
import hashlib
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import urllib.request

REPO = "https://github.com/egortter/MultiLingo.git"
MEDIA = "https://media.githubusercontent.com/media/egortter/MultiLingo"
TYPES = set("txt md py js css html svg woff2 json jpg webp png ico gif wav mp3".split())
AUDIO = {"Audio/script_stt.py", "Audio/script_tts.py"}
for folder, names in (
    ("vits-ljs", "tokens.txt lexicon.txt vits-ljs.onnx"),
    ("sherpa-onnx-whisper-tiny", "tiny-tokens.txt tiny-encoder.int8.onnx tiny-decoder.int8.onnx"),
    ("sherpa-onnx-zipformer-en-2023-06-26", "tokens.txt " + " ".join(
        f"{part}-epoch-99-avg-1.int8.onnx" for part in ("encoder", "decoder", "joiner"))),
):
    AUDIO.update(f"Audio/{folder}/{file}" for file in names.split())
MB = 1024 * 1024


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def git(*args, stdin=b""):
    return subprocess.run(
        ["/usr/bin/git", "-c", "core.hooksPath=/dev/null", "-c", "gc.auto=0",
         "-c", "http.followRedirects=false", "-c", "remote.origin.url=" + REPO,
         "-c", "remote.origin.promisor=true", *args],
        input=stdin, stdout=subprocess.PIPE, check=True, timeout=100, cwd=cache,
        env=dict(PATH="/usr/bin:/bin", HOME=str(cache), TMPDIR=str(cache),
                 GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", GIT_NO_LAZY_FETCH="1",
                 GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https", GIT_LFS_SKIP_SMUDGE="1"),
    ).stdout


def selected(name):
    parts = name.split("/")
    return name in AUDIO or (
        parts[0] == "web_demo" and Path(name).suffix[1:].lower() in TYPES
        and not any(p.startswith(".") or p.lower() in {"", "data", "__pycache__", "venv", "node_modules"}
                    or ".access" in p.lower() for p in parts)
    )


def files(repo, sha):
    fetch = ("-C", str(repo), "fetch", "--no-tags", "--no-recurse-submodules",
             "--no-write-fetch-head", "--filter=blob:none")
    git(*fetch, "--depth=1", "origin", sha)
    tree = git("-C", str(repo), "ls-tree", "-rz", sha, "--", "web_demo/", *sorted(AUDIO))
    blobs = {}
    for entry in tree.rstrip(b"\0").split(b"\0"):
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.split()
        name = name.decode()
        if mode in (b"100644", b"100755") and kind == b"blob" and selected(name):
            blobs[name] = oid
    check(AUDIO | {"web_demo/app.py", "web_demo/static/index.html"} <= blobs.keys(), "missing files")
    check(len(blobs) <= 1500, "too many files")
    ids = b"\n".join(sorted(set(blobs.values()))) + b"\n"
    git(*fetch, "--stdin", "origin", stdin=ids)
    sizes = git("-C", str(repo), "cat-file", "--batch-check=%(objectname) %(objectsize)", stdin=ids)
    sizes = {k: int(v) for k, v in (row.split() for row in sizes.splitlines())}
    check(sum(sizes[x] for x in blobs.values()) <= 160 * MB, "source size")
    return blobs


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def model(sha, name, pointer, output, temp):
    match = re.fullmatch(rb"version https://git-lfs.github.com/spec/v1\noid sha256:([a-f0-9]{64})\nsize (\d{1,10})\n?", pointer)
    check(match, "invalid LFS pointer " + name)
    oid, size = match[1].decode(), int(match[2])
    check(0 < size <= 160 * MB, "model size")
    saved = cache / "models" / oid
    check(not saved.is_symlink(), "linked model")
    cached = saved.exists()
    if cached:
        check(saved.is_file() and saved.stat().st_size == size, "cached model size")
        stream = saved.open("rb")
    else:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
        stream = opener.open(f"{MEDIA}/{sha}/{name}", timeout=40)
    digest = hashlib.sha256()
    with stream, output.open("xb") as dest:
        while chunk := stream.read(MB):
            check(dest.tell() + len(chunk) <= size, "oversize model")
            digest.update(chunk)
            dest.write(chunk)
        check(dest.tell() == size and digest.hexdigest() == oid, "invalid model " + name)
    if not cached:
        shutil.copyfile(output, temp)
        os.replace(temp, saved)


def publish(site, ready, sha):
    target = cache / "candidate"
    marker = site.parent / "ready"
    marker.write_text(sha + "\n", encoding="ascii")
    if target.exists():
        check(target.is_dir() and target.stat().st_uid == os.getuid(), "bad candidate")
    ready.unlink(missing_ok=True)
    if target.exists():
        exchange = ctypes.CDLL(None, use_errno=True).renameat2
        if exchange(-100, bytes(site), -100, bytes(target), 2) != 0:  # Linux RENAME_EXCHANGE
            raise OSError(ctypes.get_errno(), "atomic directory exchange failed")
    else:
        site.rename(target)
    os.replace(marker, ready)


def main():
    check(cache.is_absolute() and cache.resolve(strict=True) == cache and cache.is_dir(), "bad cache")
    check(os.getuid() != 0 and cache.stat().st_uid == os.getuid() and not cache.stat().st_mode & 0o022, "cache owner")
    lock = os.open(cache, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    for name in ("ready", "candidate", "models", "repo.git"):
        check(not (cache / name).is_symlink(), "linked cache entry")
    line = git("ls-remote", "--refs", REPO, "refs/heads/main").decode()
    check(re.fullmatch(r"[a-f0-9]{40}\trefs/heads/main\n", line), "invalid head")
    sha = line[:40]
    if len(sys.argv) > 2 and sys.argv[2] == sha:
        (cache / "ready").unlink(missing_ok=True)
        return
    if shutil.disk_usage(cache).free < 3 * 1024 * MB:
        raise RuntimeError("low disk space")
    repo = cache / "repo.git"
    for folder in (repo, cache / "models"):
        folder.mkdir(mode=0o700, exist_ok=True)
    check(not any(p.is_symlink() for p in repo.rglob("*")), "linked git entry")
    git("init", "--bare", "--quiet", "--template=", str(repo))
    blobs = files(repo, sha)
    with tempfile.TemporaryDirectory(dir=cache, prefix=".build-") as work:
        site = Path(work) / "site"
        total = 0
        for name, oid in blobs.items():
            raw = git("-C", str(repo), "cat-file", "blob", oid.decode())
            output = site / name
            output.parent.mkdir(exist_ok=True, parents=True)
            if name.endswith(".onnx"):
                model(sha, name, raw, output, Path(work) / "download")
            else:
                check(not raw.startswith(b"version https://git-lfs.github.com/spec/v1"), "unexpected LFS")
                output.write_bytes(raw)
            total += output.stat().st_size
            check(total <= 600 * MB, "release size")
            output.chmod(0o644)
        publish(site, cache / "ready", sha)


if __name__ == "__main__":
    cache = Path(sys.argv[1])
    os.umask(0o022)
    signal.alarm(600)
    for limit, cap in ((resource.RLIMIT_FSIZE, 192 * MB), (resource.RLIMIT_AS, 768 * MB)):
        soft, hard = resource.getrlimit(limit)
        if soft == resource.RLIM_INFINITY or soft > cap:
            resource.setrlimit(limit, (cap, hard))
    main()
