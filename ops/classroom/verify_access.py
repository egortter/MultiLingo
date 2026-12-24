"""Check the real HTTPS round trip with disposable slot 0, never with student codes."""
from contextlib import closing
from hashlib import sha256
import http.client
import secrets
import subprocess
import sys
import ml_sql


def main():
    if len(sys.argv) < 2:
        raise SystemExit("Pass your SSH destination or an SSH argument list")
    code = secrets.token_urlsafe(24)
    def allow(action):
        command = f"sudo -n /usr/bin/python3 -I -B /opt/multilingo-classroom/allow.py {action} 0"
        subprocess.run(["ssh", "-o", "BatchMode=yes", *sys.argv[1:], command],
                       check=True, input=sha256(code.encode()).hexdigest().encode(),
                       stdout=subprocess.DEVNULL, timeout=20)
    def status(body=None):
        with closing(http.client.HTTPSConnection(ml_sql.HOST, timeout=10)) as conn:
            conn.request("POST", ml_sql.PATH, body, {"Authorization": "Bearer " + code,
                         "User-Agent": "MultiLingo-SQL/1"})
            with conn.getresponse() as r:
                assert "no-store" in r.getheader("cache-control", "")
                assert r.getheader("cf-cache-status", "").upper() != "HIT"
                print("HTTP", r.status, "no-store")
                return r.status
    try:
        allow("grant")
        assert status() == 200 and status(b"not empty") == 413
        ml_sql.run(code, ".tables")
        ml_sql.run(code, "SELECT COUNT(*) AS students FROM users")
        ml_sql.run(code, "SELECT COUNT(*) AS first_lesson FROM attempts a JOIN users u ON a.user_id=u.id")
    finally:
        allow("revoke")
    assert status() == 401
    print("Revocation effective")


if __name__ == "__main__":
    main()
