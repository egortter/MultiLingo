"""Private, temporary login demo. No public bind, no production keys or database."""
import os
from pathlib import Path
import secrets
import sys
import tempfile

import uvicorn
from starlette.middleware.trustedhost import TrustedHostMiddleware


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Pass a path to the backend checkout")
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "web_demo"))
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(MULTILINGO_ACCOUNT_MODE="1", MULTILINGO_LOOPBACK_TEST="1",
                          MULTILINGO_BACKEND_DIR=str(Path(sys.argv[1]).resolve()),
                          MULTILINGO_DB_PATH=str(Path(temp).resolve() / "test.sqlite3"),
                          ENGLISH_APP_DB_PATH=str(Path(temp).resolve() / "test.sqlite3"),
                          JWT_SECRET_KEY=secrets.token_urlsafe(48),
                          MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48))
        from app import app
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
        print("http://localhost:18761/auth.html#register", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=18761, proxy_headers=False, access_log=False,
                    server_header=False, limit_concurrency=8, ws="none")


if __name__ == "__main__":
    main()
