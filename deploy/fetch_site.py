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
AUDIO = {"Audio/stt_by_path.py", "Audio/script_zipgs.py", "Audio/script_tts.py"}
for folder, names in (
    ("vits-ljs", "tokens.txt lexicon.txt vits-ljs.onnx"),
    ("sherpa-onnx-zipformer-gigaspeech-2023-12-12", "tokens.txt test_wavs/1221-135766-0002.wav " + " ".join(
        f"{part}-epoch-30-avg-1.int8.onnx" for part in ("encoder", "decoder", "joiner"))),
):
    AUDIO.update(f"Audio/{folder}/{file}" for file in names.split())
MB = 1024 * 1024
INTERVIEWS = "Audio/Speaking/task_41/"
QUESTION = re.compile(r"[1-9][0-9]*_[1-5]\.txt")
# Temporary, administrator-installed changes already live but not yet in main.
# Never use a patch supplied by the repository or the writable download cache.
LIVE_SECTIONS = Path(__file__).with_name("live-sections.patch")
LISTENING = ("task_1", "task_2", "tasks_3_9")
CLIP = re.compile(r"([0-9]+)(?:\.mp3|(?:_ans)?\.txt)")


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def git(*args, stdin=b"", timeout=100):
    return subprocess.run(
        ["/usr/bin/git", "-c", "core.hooksPath=/dev/null", "-c", "gc.auto=0",
         "-c", "http.followRedirects=false", "-c", "remote.origin.url=" + REPO,
         "-c", "remote.origin.promisor=true", *args],
        input=stdin, stdout=subprocess.PIPE, check=True, timeout=timeout, cwd=cache,
        env=dict(PATH="/usr/bin:/bin", HOME=str(cache), TMPDIR=str(cache),
                 GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", GIT_NO_LAZY_FETCH="1",
                 GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https", GIT_LFS_SKIP_SMUDGE="1"),
    ).stdout


def selected(name):
    if name.startswith(INTERVIEWS):
        return bool(QUESTION.fullmatch(name[len(INTERVIEWS):]))
    if name.startswith("Audio/Listening/"):
        name = "eng_1_9/" + name.removeprefix("Audio/Listening/")
    parts = name.split("/")
    if parts[0] == "eng_1_9":
        return len(parts) == 3 and parts[1] in LISTENING and (
            parts[2] == f"head_{parts[1]}.txt" or bool(CLIP.fullmatch(parts[2])))
    if name.startswith("web_demo/static/") and ("eng_1_9" in parts or "Listening" in parts or name.endswith("_ans.txt")):
        return False
    return name in AUDIO or (
        parts[0] == "web_demo" and Path(name).suffix[1:].lower() in TYPES
        and not any(p.startswith(".") or p.lower() in {"", "data", "__pycache__", "venv", "node_modules"}
                    or ".access" in p.lower() for p in parts)
    )


def tree_files(repo, sha, *paths):
    tree = git("-C", str(repo), "ls-tree", "-rz", sha, "--", *paths)
    blobs = {}
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.split()
        name = name.decode()
        if mode in (b"100644", b"100755") and kind == b"blob" and selected(name):
            blobs[name] = oid
    return blobs


def listening_files(repo, sha):
    clips = tree_files(repo, sha, "Audio/Listening/", "eng_1_9/")
    # Keep the location expected by the currently deployed listening reader.
    if any(path.startswith("Audio/Listening/") for path in clips):
        clips = {"eng_1_9/" + path.removeprefix("Audio/Listening/"): oid
                 for path, oid in clips.items() if path.startswith("Audio/Listening/")}
    for folder in LISTENING:
        prefix = f"eng_1_9/{folder}/"
        numbers = {m[1] for path in clips if path.startswith(prefix)
                   and (m := CLIP.fullmatch(path[len(prefix):]))}
        check(numbers and prefix + f"head_{folder}.txt" in clips, "missing listening block " + folder)
        for number in numbers:
            check(all(prefix + number + suffix in clips for suffix in (".mp3", ".txt", "_ans.txt")),
                  "incomplete listening exercise " + prefix + number)
    return clips


def files(repo, sha):
    fetch = ("-C", str(repo), "fetch", "--no-tags", "--no-recurse-submodules",
             "--no-write-fetch-head", "--filter=blob:none")
    git(*fetch, "--depth=1", "origin", sha)
    blobs = tree_files(repo, sha, "web_demo/", INTERVIEWS, *sorted(AUDIO))
    with_listening = "web_demo/parts/listening_bank.py" in blobs or LIVE_SECTIONS.is_file()
    if with_listening:
        blobs.update(listening_files(repo, sha))
    check(AUDIO | {"web_demo/app.py", "web_demo/static/index.html"} <= blobs.keys(), "missing files")
    check(len(blobs) <= 1500, "too many files")
    ids = b"\n".join(sorted(set(blobs.values()))) + b"\n"
    # Allow for the initial download of the MP3 corpus within the 600 s job.
    git(*fetch, "--stdin", "origin", stdin=ids, timeout=450 if with_listening else 100)
    sizes = git("-C", str(repo), "cat-file", "--batch-check=%(objectname) %(objectsize)", stdin=ids)
    sizes = {k: int(v) for k, v in (row.split() for row in sizes.splitlines())}
    check(sum(sizes[x] for x in blobs.values()) <= 160 * MB, "source size")
    for path, oid in blobs.items():
        if path.startswith(INTERVIEWS):
            check(0 < sizes[oid] <= 64 * 1024, "invalid interview file size " + path)
        if path.startswith("eng_1_9/"):
            limit = 32 * MB if path.endswith(".mp3") else 64 * 1024
            check(0 < sizes[oid] <= limit, "invalid listening file size " + path)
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


def retain_live_sections(site):
    if not LIVE_SECTIONS.is_file():
        return
    info = LIVE_SECTIONS.lstat()
    check(info.st_uid == 0 and not info.st_mode & 0o022 and not LIVE_SECTIONS.is_symlink(),
          "untrusted live sections")
    # Apply as the isolated fetch user, only within the new copy. A conflict
    # stops this release before the running site or its sessions are touched.
    git("-C", str(site), "apply", "--include=web_demo/*", str(LIVE_SECTIONS))
    for name in ("parts/listening_bank.py", "dictionary_service.py", "static/src/selection.js"):
        check((site / "web_demo" / name).is_file(), "missing live section " + name)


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
        retain_live_sections(site)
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
