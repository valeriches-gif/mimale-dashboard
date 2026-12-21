"""Functional tests for the owner service. Only the test's ephemeral loopback port is used."""
import base64
import gzip
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import settings_server as service
from access import SafeError
from . import accounts, build, connections, publish, snapshot, vault


OWNER = b"fixture-owner-credential-only"
KEY = "fixture-test-ozon-api-value"
REPORT = dict(start="2026-07-14", end="2026-07-14", rows=[],
              items=[dict(m="Ozon", id="123", n="Fixture-only catalogue")])


def b64(value):
    return base64.b64encode(value).decode("ascii")


def page(bundle):
    # Keep the real envelope and parser. No application assets or real exports are read.
    return "const payload=" + json.dumps(bundle) + ";\n"


class Settings(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        private = root / "private"
        private.mkdir()
        index = root / "docs" / "index.html"
        self.enterContext(patch.multiple(build, ROOT=root, VAULT=private, WORK=root / "work",
                                         html=page, passphrase=lambda: OWNER))
        self.enterContext(patch.object(accounts, "FILE", private / "team.dpapi"))
        self.enterContext(patch.object(vault, "FILE", private / "daily.dpapi"))
        self.enterContext(patch.object(service.daily, "STATUS", private / "daily-status.txt"))
        self.enterContext(patch.multiple(service, PAGE=index, PENDING=private / "team-pending.txt"))
        self.enterContext(patch.object(publish, "git", side_effect=AssertionError("Git disabled")))
        self.enterContext(patch.object(publish, "check", return_value="test-commit"))
        self.publish = self.enterContext(patch.object(publish, "publish", return_value="next-test-commit"))
        self.connect = self.enterContext(patch.object(connections, "connect"))
        self.enterContext(patch.object(service.daily, "run", side_effect=AssertionError("No API calls")))
        if self._testMethodName != "test_owner_roundtrip_and_single_use":
            # Only the interoperability test needs the full production work factor.
            self.enterContext(patch.object(build, "ROUNDS", 10000))
        sealed = build.seal(gzip.compress(json.dumps(REPORT).encode()), OWNER)
        build.save(index, page(sealed))
        self.server = self.enterContext(service.LocalServer((service.HOST, 0)))
        self.origin = f"http://127.0.0.1:{self.server.server_port}"
        self.remote = service.ORIGINS[1]
        self.enterContext(patch.object(service, "ORIGINS", (self.origin, self.remote)))
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .025},
                                       daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join, 5)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, **headers):
        client = HTTPConnection(*self.server.server_address, timeout=30)
        try:
            raw = json.dumps(body).encode() if body is not None else None
            client.request(method, path, body=raw, headers={"Content-Type": "application/json", **headers})
            result = client.getresponse()
            return result.status, result.headers, result.read()
        finally:
            client.close()

    def prepare(self, command, secret=OWNER):
        code, headers, raw = self.request("POST", "/challenge", {}, Origin=self.remote)
        self.assertEqual(code, 200)
        self.assertEqual(headers["Access-Control-Allow-Origin"], self.remote)
        self.assertEqual(headers["Cache-Control"], "no-store")
        salt = json.loads(raw)["salt"]
        challenge = base64.b64decode(salt, validate=True)
        self.assertEqual(len(challenge), 24)
        key = hashlib.pbkdf2_hmac("sha256", secret, b"mimale-settings-v1:" + challenge,
                                  build.ROUNDS, dklen=32)
        aes, iv = AESGCM(key), os.urandom(12)
        raw = json.dumps(command, ensure_ascii=False).encode()
        cipher = aes.encrypt(iv, raw, b"mimale-settings-request-v1")
        return dict(salt=salt, iv=b64(iv), cipher=b64(cipher)), aes

    def send(self, box, aes):
        code, headers, raw = self.request("POST", "/settings", box, Origin=self.remote)
        self.assertEqual(code, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn(OWNER, raw)
        self.assertNotIn(KEY.encode(), raw)
        reply = json.loads(raw)
        self.assertEqual(set(reply), {"iv", "cipher"})
        self.assertNotEqual(reply["iv"], box["iv"])
        outcome = aes.decrypt(base64.b64decode(reply["iv"]), base64.b64decode(reply["cipher"]),
                              b"mimale-settings-response-v1")
        return json.loads(outcome)

    def call(self, action, **values):
        return self.send(*self.prepare(dict(action=action, **values)))

    def test_owner_roundtrip_and_single_use(self):
        self.assertEqual(build.ROUNDS, 600000)
        box, aes = self.prepare(dict(action="status"))
        state = self.send(box, aes)
        self.assertEqual(state["team"], [])
        self.assertFalse(state["pending"])
        self.assertEqual(set(state["connections"]), {"WB", "Ozon"})
        code, _, raw = self.request("POST", "/settings", box, Origin=self.remote)
        self.assertEqual((code, raw), (403, b""))

    def test_other_password_and_expired_challenge(self):
        command = dict(action="connect", market="Ozon", client="3", key=KEY)
        box, _ = self.prepare(command, b"fixture-unrelated-password")
        code, _, raw = self.request("POST", "/settings", box, Origin=self.remote)
        self.assertEqual((code, raw), (403, b""))
        self.assertNotIn(box["salt"], self.server.pending)
        expired, _ = self.prepare(command)
        with self.server.lock:
            self.server.pending[expired["salt"]] = 0
        code, _, raw = self.request("POST", "/settings", expired, Origin=self.remote)
        self.assertEqual((code, raw), (403, b""))
        self.connect.assert_not_called()

    def test_origins_hosts_and_paths(self):
        for origin in (self.origin, self.remote):
            code, headers, _ = self.request("OPTIONS", "/challenge", Origin=origin)
            self.assertEqual(code, 204)
            self.assertEqual(headers["Access-Control-Allow-Origin"], origin)
        for headers in ({}, {"Origin": "null"}, {"Origin": "https://other.invalid"},
                        {"Origin": self.origin, "Host": "other.invalid"}):
            for path in ("/challenge", "/settings"):
                # The browser checks preflight first. A rejected request is not read.
                for method in ("OPTIONS", "POST"):
                    code, response, raw = self.request(method, path, **headers)
                    self.assertEqual((code, raw), (403, b""))
                    self.assertNotIn("Access-Control-Allow-Origin", response)
        self.assertFalse(self.server.pending)
        for path in ("/", "/?check=1"):
            code, headers, raw = self.request("GET", path)
            self.assertEqual(code, 200)
            self.assertEqual(headers["X-Frame-Options"], "DENY")
            self.assertEqual(raw, service.PAGE.read_bytes())
            self.assertNotIn(OWNER, raw)
            self.assertNotIn(b"Fixture-only catalogue", raw)
        self.assertEqual(self.request("GET", "/", Host="other.invalid")[0], 404)
        for path in ("/settings", "/challenge", "/docs/index.html", "/private/", "/index.html"):
            code, _, raw = self.request("GET", path)
            self.assertEqual((code, raw), (404, b""))

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_connect_and_sanitized_errors(self):
        command = dict(action="connect", market="Ozon", client="55", key=KEY)
        box, aes = self.prepare(command)
        self.assertNotIn(KEY, json.dumps(box))
        self.connect.side_effect = lambda *args: vault.update("Ozon", None, {"client": "55", "key": KEY})
        result = self.send(box, aes)
        self.connect.assert_called_once_with("Ozon", KEY, "55")
        self.assertTrue(result["connections"]["Ozon"]["connected"])
        self.assertNotIn(KEY, json.dumps(result))
        self.assertNotIn(KEY.encode(), vault.FILE.read_bytes())
        self.connect.side_effect = RuntimeError(KEY)
        error = self.call(**command)
        self.assertIn("error", error)
        self.assertNotIn(KEY, json.dumps(error))
        self.assertFalse(self.call("disconnect", market="Ozon")["connections"]["Ozon"]["connected"])

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_team_publish_error_recovery_and_rotation(self):
        self.publish.side_effect = SafeError("Пробная ошибка публикации")
        result = self.call("create", role="stock", name="Сотрудник А")
        self.assertTrue(result["pending"])
        self.assertTrue(result["publishError"])
        key = result["issued"]
        member = result["team"][0]
        self.assertEqual(set(member), {"name", "role", "id"})
        self.assertNotIn(key.encode(), accounts.FILE.read_bytes())
        self.assertNotIn(key.encode(), service.PENDING.read_bytes())
        self.assertNotIn(key, json.dumps(self.call("status")))
        self.publish.side_effect = None
        retry = self.call("publish")
        self.assertFalse(retry["pending"])
        self.assertFalse(retry["publishError"])
        self.assertIsNone(retry["issued"])
        self.assertEqual(retry["team"], [member])
        self.assertEqual(accounts.read()[0]["password"], key)
        self.assertEqual(self.publish.call_count, 2)
        hosted, head = self.publish.call_args.args
        self.assertEqual(head, "test-commit")
        for value in (key, OWNER.decode(), member["name"], "Fixture-only catalogue"):
            self.assertNotIn(value, hosted)
        build.save(service.PAGE, hosted)
        self.assertEqual(snapshot.open_report(), REPORT)
        self.assertIn(key.split("-")[1], hosted)
        changed = self.call("role", id=member["id"], role="manager")
        self.assertEqual(changed["team"][0]["role"], "manager")
        self.assertNotEqual(changed["issued"], key)
        self.assertNotIn(key.split("-")[1], self.publish.call_args.args[0])
        deleted = self.call("delete", id=member["id"])
        self.assertEqual(deleted["team"], [])
        self.assertNotIn('"members"', self.publish.call_args.args[0])
