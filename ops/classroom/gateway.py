"""Read-only API. No SQL, credentials or body data are sent to the SQLite worker."""
import asyncio
from collections import defaultdict, deque
import hashlib
import hmac
import json
from pathlib import Path
import re
import time

import uvicorn
from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Route

SOCKET = "/run/multilingo-select.sock"
CODES = Path("/etc/multilingo-classroom/readers.json")
CLIENT = Path(__file__).with_name("ml_sql.py")
HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
           "Content-Security-Policy": "default-src 'none'", "Referrer-Policy": "no-referrer"}
LIMITS = defaultdict(deque)
WORKERS = asyncio.Semaphore(3)


def allowed_slot(value):
    match = re.fullmatch(r"Bearer ([a-zA-Z0-9_-]{32})", value)
    if not match:
        return None
    candidate = hashlib.sha256(match[1].encode("ascii")).hexdigest()
    now = time.time()
    for slot, entry in json.loads(CODES.read_bytes()).items():
        if hmac.compare_digest(entry["digest"], candidate) and now < entry["until"]:
            return slot
    return None


def too_fast(slot):
    now = time.monotonic()
    hits = LIMITS[slot]
    while hits and hits[0] < now - 60:
        hits.popleft()
    if len(hits) >= 45:
        return True
    hits.append(now)
    return False


async def snapshot():
    reader, writer = await asyncio.open_unix_connection(SOCKET)
    try:
        size = int.from_bytes(await reader.readexactly(4), "big")
        if not 0 < size <= 2_500_000:
            raise ValueError("Invalid snapshot length")
        return await reader.readexactly(size)
    finally:
        writer.close()
        await writer.wait_closed()


def fail(status):
    return Response(status_code=status, headers=HEADERS)


def for_client(data, version, slot):
    tables = json.loads(data)["tables"]
    student = slot in {"1", "2", "3", "4", "5"}
    for name in ("cards", "relatives"):
        if version != "3":
            tables.pop(name, None)
        elif not student:
            tables[name]["rows"] = []
    if version not in ("2", "3"):
        # Old clients require the original schema. Project it here, outside SQLite.
        users = tables["users"]
        if users["columns"][:2] != ["id", "learning_goal"]:
            raise ValueError("Unexpected columns")
        users["columns"] = users["columns"][:2]
        users["rows"] = [row[:2] for row in users["rows"]]
        tables["web_profiles"] = {"columns": ["user_id", "occupation"], "rows": []}
    elif not student:
        # Temporary connectivity checks don't need authentication data.
        for row in tables["users"]["rows"]:
            row[2:] = ["[скрыто]", "[скрыто]"]
    return json.dumps({"tables": tables}, allow_nan=False, separators=(",", ":")).encode("ascii")


async def tables(request):
    if request.method != "POST":
        return fail(405)
    if request.headers.get("x-forwarded-proto") != "https":
        return fail(426)
    if request.url.query:
        return fail(400)
    if request.headers.get("content-length", "0") != "0":
        return fail(413)
    if request.headers.get("origin") or len(request.headers.getlist("authorization")) != 1:
        return fail(401)
    try:
        header = request.headers["authorization"]
        slot = allowed_slot(header)
        if slot is None:
            return fail(401)
        # Cloudflare may stream an empty POST with chunked transfer encoding.
        async with asyncio.timeout(3):
            async for chunk in request.stream():
                if chunk:
                    return fail(413)
        if too_fast(slot):
            return fail(429)
        # Queue a simultaneous classroom start, keeping at most three workers on the VPS.
        async with asyncio.timeout(9):
            async with WORKERS:
                data = await asyncio.wait_for(snapshot(), timeout=5)
        if allowed_slot(header) != slot:
            return fail(401)
        data = for_client(data, request.headers.get("x-multilingo-sql"), slot)
        return Response(data, media_type="application/json", headers=HEADERS)
    except Exception:
        return fail(503)


async def client(request):
    if request.url.query or request.headers.get("x-forwarded-proto") != "https":
        return fail(400)
    return Response(CLIENT.read_bytes(), media_type="application/octet-stream",
                    headers={**HEADERS, "Content-Disposition": 'attachment; filename="ml_sql.py"'})


app = Starlette(routes=[
    Route("/api/classroom/v1/tables", tables, methods=["GET", "POST"]),
    Route("/ml_sql.py", client, methods=["GET"]),
])
app.router.redirect_slashes = False

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=18764, proxy_headers=False, ws="none",
                server_header=False, access_log=False, limit_concurrency=20, timeout_keep_alive=3,
                http="h11", h11_max_incomplete_event_size=16384)
