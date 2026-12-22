import asyncio
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

import gateway


class Requests(unittest.IsolatedAsyncioTestCase):
    def test_client_versions(self):
        users = {"columns": ["id", "learning_goal", "login_hash", "password_hash"],
                 "rows": [[1, "study", "test-login", "test-password"]]}
        tables = {"users": users,
                  "cards": {"columns": ["word"], "rows": [["apple"]]},
                  "relatives": {"columns": ["word"], "rows": [["pear"]]}}
        body = json.dumps({"tables": tables}).encode()
        old = json.loads(gateway.for_client(body, None, "1"))["tables"]
        self.assertEqual(set(old), {"users", "web_profiles"})
        self.assertEqual(old["users"]["rows"], [[1, "study"]])
        self.assertEqual(old["web_profiles"]["rows"], [])
        self.assertEqual(json.loads(gateway.for_client(body, "2", "1"))["tables"], {"users": users})

        self.assertNotIn(b"test-password", gateway.for_client(body, "2", "0"))
        for slot in ("1", "2", "3", "4", "5"):
            self.assertEqual(json.loads(gateway.for_client(body, "3", slot))["tables"], tables)
        for slot in ("0", "6"):
            limited = json.loads(gateway.for_client(body, "3", slot))["tables"]
            self.assertEqual(limited["users"]["rows"][0][2:], ["[скрыто]"] * 2)
            for name in ("cards", "relatives"):
                self.assertEqual(limited[name], {"columns": ["word"], "rows": []})

    async def test_access(self):
        with tempfile.TemporaryDirectory() as d:
            grants = Path(d) / 'readers.json'
            digest = hashlib.sha256(b'x' * 32).hexdigest()
            call = AsyncMock(return_value=b'{"tables":{"users":{"columns":["id","learning_goal"],"rows":[]}}}')
            def set_expiry(when):
                grants.write_text(json.dumps({"1": {"digest": digest, "until": when}}))
            async def request(code, method="POST", proto="https", body=b""):
                async def receive():
                    return {"type": "http.request", "body": body, "more_body": False}
                headers = [(b"x-forwarded-proto", proto.encode())]
                if code:
                    headers.append((b"authorization", b"Bearer " + code))
                from starlette.requests import Request
                return await gateway.tables(Request({"type": "http", "path": "/api/classroom/v1/tables",
                    "scheme": "http", "query_string": b"", "headers": headers, "method": method}, receive))

            with patch.object(gateway, "CODES", grants), patch.object(gateway, "snapshot", call):
                set_expiry(time.time() + 300)
                code = b'x' * 32
                self.assertEqual((await request(code, "GET")).status_code, 405)
                self.assertEqual((await request(code, proto="http")).status_code, 426)
                self.assertEqual((await request(code, body=b"sql")).status_code, 413)
                self.assertEqual((await request(None)).status_code, 401)
                self.assertEqual((await request(b'y' * 32)).status_code, 401)
                call.assert_not_awaited()
                answer = await request(code)
                self.assertEqual(answer.status_code, 200)
                self.assertIn("no-store", answer.headers["Cache-Control"])
                call.assert_awaited_once_with()
                set_expiry(time.time() - 1)
                self.assertEqual((await request(code)).status_code, 401)
                grants.write_text("{}")
                self.assertEqual((await request(code)).status_code, 401)
                call.assert_awaited_once()
                set_expiry(time.time() + 300)
                async def read():
                    await asyncio.sleep(0.01)
                    return b'{"tables":{"users":{"columns":["id","learning_goal"],"rows":[]}}}'
                with patch.object(gateway, "snapshot", read), patch.object(gateway, "WORKERS", asyncio.Semaphore(3)):
                    answers = await asyncio.gather(*(request(code) for _ in range(5)))
                    self.assertEqual([r.status_code for r in answers], [200] * 5)


if __name__ == "__main__":
    unittest.main()
