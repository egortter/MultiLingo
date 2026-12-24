"""One local socket request, no client parameters or SQL. Stdout goes to the socket."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from projection import export


def snapshot(path, training=None):
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1, isolation_level=None)) as source:
        source.execute("PRAGMA query_only=ON")
        source.execute("PRAGMA trusted_schema=OFF")
        source.execute("PRAGMA temp_store=MEMORY")
        deadline = time.monotonic() + 2
        source.set_progress_handler(lambda: time.monotonic() > deadline, 2000)
        tables = export(source, training)
    return json.dumps({"tables": tables}, allow_nan=False, separators=(",", ":")).encode("ascii")


if __name__ == "__main__":
    try:
        grants = Path(__file__).with_name("training.json")
        training = json.loads(grants.read_bytes()) if grants.exists() else {}
        body = snapshot(Path("/var/lib/multilingo-web/site.sqlite3"), training)
        if len(body) > 2_500_000:
            raise ValueError("Snapshot too large")
        # A partial response on timeout or a broken pipe must not become a valid snapshot.
        sys.stdout.buffer.write(len(body).to_bytes(4, "big") + body)
    except Exception as error:
        print("Snapshot unavailable", type(error).__name__, file=sys.stderr)
        sys.exit(1)
