"""Offline tests. Credentials, products and prefilled client ID are all fictitious."""
import base64
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from access import OZ, Reader, SafeError
from dashboard_tools import connections as cfg, vault


MINIMAL = (1 << 30) | (1 << 13) | (1 << 2)
OZ_KEY = "dummy-ozon-credential"
SAMPLE = {"items": [{"m": "WB", "id": "5"}], "prices": {"rows": [{"route": "9", "id": "89"}]}}


def token(mask=MINIMAL, account=3, exp=4102444800):
    claims = json.dumps({"s": mask, "acc": account, "exp": exp}).encode()
    return "demo." + base64.urlsafe_b64encode(claims).decode() + ".test"


class Connections(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.enterContext(patch.object(vault, "FILE", self.folder / "daily.dpapi"))
        self.enterContext(patch.object(cfg.snapshot, "open_report", return_value=SAMPLE))
        self.enterContext(patch("access.ssl.create_default_context"))
        self.requests = self.enterContext(patch.object(Reader, "call", side_effect=self.reply))
        if os.name != "nt":
            # Exercise the same atomic read/write code on non-Windows test runners.
            from cryptography.fernet import Fernet
            cipher = Fernet(Fernet.generate_key())
            self.enterContext(patch.object(vault, "_dpapi", side_effect=lambda raw, encrypt:
                                           cipher.encrypt(raw) if encrypt else cipher.decrypt(raw)))
        self.wb_id, self.oz_sku, self.roles = 5, 89, [{"name": "Admin read only"}]
        (self.folder / "client_id.txt").write_text("123\n", encoding="ascii")

    def reply(self, url, body=None, **kw):
        if url.endswith("/ping"):
            return {"Status": "OK"}
        if url == cfg.FUNNEL:
            return {"data": {"products": [{"product": {"nmId": self.wb_id, "brandName": "Mimale baby"}}]}}
        if url == OZ + "/v1/roles":
            return {"roles": self.roles}
        if url == cfg.INFO:
            return {"items": [{"id": 9, "sku": self.oz_sku}]}
        self.fail("Unexpected method")

    def test_partial_pair_and_removal(self):
        self.assertEqual(cfg.status()["Ozon"]["client"], "123")
        cfg.connect("WB", token())
        self.assertFalse(vault.ready())
        with self.assertRaises(SafeError):
            vault.load()
        wb = cfg.status()["WB"]
        self.assertTrue(wb["connected"])
        self.assertEqual(wb["permissions"], ["Только чтение", "Финансы", "Аналитика"])
        self.assertEqual(wb["expires"], "2100-01-01")
        self.assertTrue(wb["checked"].endswith("+03:00"))
        cfg.connect("Ozon", OZ_KEY)
        self.assertTrue(vault.ready())
        self.assertEqual(vault.load(), (token(), "123", OZ_KEY))
        before = vault.FILE.read_bytes()
        self.assertNotIn(OZ_KEY.encode(), before)
        self.assertNotIn(token().encode(), before)
        for secret in (token(), OZ_KEY):
            self.assertNotIn(secret, json.dumps(cfg.status()))
        cfg.disconnect("WB")
        self.assertFalse(vault.ready())
        self.assertFalse(cfg.status()["WB"]["saved"])
        self.assertTrue(cfg.status()["Ozon"]["connected"])
        cfg.disconnect("Ozon")
        self.assertFalse(vault.FILE.exists())

    def test_legacy_and_empty_recheck(self):
        pair = [token(MINIMAL | (1 << 6) | (1 << 7)), "321", OZ_KEY]
        vault.FILE.write_bytes(vault._dpapi(json.dumps(pair).encode(), encrypt=True))
        self.assertEqual(vault.load(), tuple(pair))
        self.assertEqual(len(cfg.status()["WB"]["permissions"]), 5)
        self.assertIsNone(cfg.status()["Ozon"]["checked"])
        with self.assertRaises(SafeError):
            cfg.connect("Ozon", "", "123")
        self.requests.assert_not_called()
        cfg.connect("Ozon", "")
        self.assertTrue(cfg.status()["Ozon"]["checked"])
        self.assertEqual(vault.load(), tuple(pair))
        cfg.disconnect("Ozon")
        cfg.connect("WB", "")
        self.assertTrue(cfg.status()["WB"]["connected"])

    def test_invalid_input_never_sent(self):
        for key in ("", "https://example.net", "value\r\nAuthorization: abc", "ошибка", OZ_KEY+"\n",
                    "AAAAA-" * 4 + "AAAAA", "MB-AAAAAAAA" + "-AAAAAA" * 5):
            for name in ("Ozon", "WB", "other"):
                with self.assertRaises(SafeError):
                    cfg.connect(name, key)
        for bad in (token(MINIMAL ^ (1 << 30)), token(1 << 30), token(account=2),
                    token(exp=1), token()+"\r", token()+" ", OZ_KEY):
            with self.assertRaises(SafeError):
                cfg.connect("WB", bad)
        with self.assertRaises(SafeError):
            cfg.connect("Ozon", OZ_KEY, "123\n")
        self.requests.assert_not_called()
        self.assertFalse(vault.FILE.exists())

    def test_roles_and_ownership_before_replacing(self):
        cfg.connect("Ozon", OZ_KEY, "123")
        cfg.connect("WB", token())
        original = vault.FILE.read_bytes()
        self.roles.append({"name": "Admin"})
        with self.assertRaises(SafeError):
            cfg.connect("Ozon", "another-fake-key", "654")
        self.roles = ["Admin read only"]
        self.oz_sku = 99
        self.wb_id = 777
        with self.assertRaises(SafeError):
            cfg.connect("Ozon", "another-fake-key", "654")
        with self.assertRaises(SafeError):
            cfg.connect("WB", token(MINIMAL | (1 << 6)))
        self.assertEqual(vault.FILE.read_bytes(), original)
        self.requests.side_effect = ValueError(OZ_KEY)
        with self.assertRaises(SafeError) as raised:
            cfg.connect("Ozon", OZ_KEY)
        self.assertNotIn(OZ_KEY, str(raised.exception))

    def test_concurrent_updates_keep_other_market(self):
        cfg.connect("WB", token())
        previous = vault.accounts()["WB"]
        cfg.connect("Ozon", OZ_KEY)
        vault.update("WB", previous, None)
        self.assertTrue(cfg.status()["Ozon"]["connected"])
        with self.assertRaises(SafeError):
            vault.update("WB", previous, previous)
        self.assertFalse(cfg.status()["WB"]["saved"])

    def test_expired_key_can_be_replaced(self):
        vault.save(token(exp=1), "123", OZ_KEY)
        wb = cfg.status()["WB"]
        self.assertTrue(wb["saved"] and wb["expired"])
        self.assertFalse(wb["connected"])
        cfg.connect("WB", token())
        self.assertEqual(vault.load(), (token(), "123", OZ_KEY))


if __name__ == "__main__":
    unittest.main()
