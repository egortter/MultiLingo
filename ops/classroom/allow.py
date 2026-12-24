"""Root-only update on the VPS. The input never contains a student's cleartext code."""
import grp
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

FILE = Path("/etc/multilingo-classroom/readers.json")


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("grant", "revoke") or sys.argv[2] not in "012345" or len(sys.argv[2]) != 1:
        raise SystemExit("Expected grant/revoke and a slot (0 for a short test, 1..5 for students)")
    action, slot = sys.argv[1:]
    os.umask(0o077)
    import fcntl
    with (FILE.parent / ".update").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        entries = json.loads(FILE.read_bytes()) if FILE.exists() else {}
        if action == "grant":
            digest = sys.stdin.buffer.read(65).decode("ascii")
            if not re.fullmatch("[a-f0-9]{64}", digest):
                raise SystemExit("Expected only a SHA256 digest")
            until = int(time.time()) + (900 if slot == "0" else 7 * 86400)
            entries[slot] = {"digest": digest, "until": until}
        else:
            entries.pop(slot, None)
        with tempfile.TemporaryDirectory(dir=FILE.parent) as tmp:
            new = Path(tmp) / "readers.json"
            new.write_text(json.dumps(entries), encoding="ascii")
            os.chown(new, 0, grp.getgrnam("mlsqlreader").gr_gid)
            new.chmod(0o640)
            new.replace(FILE)
    print(until if action == "grant" else "revoked")


if __name__ == "__main__":
    main()
