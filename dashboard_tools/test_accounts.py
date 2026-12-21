"""Offline tests, with generated credentials and a synthetic report only."""
import base64
import gzip
import hashlib
import json
import os
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from access import SafeError
from . import accounts, build


def report():
    day = "2026-12-01"
    return dict(
        start=day, end=day, updatedAt=day + "T12:30+03:00",
        stockDates=dict(WB=day, Ozon=day, internal="owner-only"),
        items=[dict(m="WB", id="55", n="Боди", t="Боди белое", stock=19, fbo=10,
                    fbs=9, archive=False, unit=340, actual=9, internal="owner-only")],
        rows=[[day, "WB", "55", 3, 1, 2000, 40, 100, 1550, 0, 2, 8],
              [day, "WB", "", 0, 0, 0, 0, 500, -500, 0, 0, 0]],
        prices={"rows": []}, extra={"credit": [[day, 80, 5]], "admin": "owner-only"},
        settings={"team": "owner-only"}, access={"role": "owner", "secret": "owner-only"},
    )


def unlock(box, password):
    salt, iv, cipher = [base64.b64decode(box[k], validate=True) for k in ("salt", "iv", "cipher")]
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, box["rounds"], 32)
    return json.loads(gzip.decompress(AESGCM(key).decrypt(iv, cipher, build.CONTEXT)))


class Staff(unittest.TestCase):
    def test_change_never_mutates_or_returns_old_password(self):
        created, first = accounts.change([], "create", name="  Анна   Т. ", role="stock")
        self.assertRegex(first, r"^MB-[A-HJ-NP-Z2-9]{8}(?:-[A-HJ-NP-Z2-9]{6}){5}$")
        ident = created[0]["id"]
        self.assertEqual(accounts.public(created), [dict(id=ident, name="Анна Т.", role="stock")])
        reset, second = accounts.change(created, "reset", id=ident)
        changed, third = accounts.change(reset, "role", id=ident, role="manager")
        self.assertEqual(len({p.split("-")[1] for p in (first, second, third)}), 3)
        self.assertEqual(created[0]["password"], first)
        self.assertEqual(reset[0]["password"], second)
        self.assertEqual(reset[0]["role"], "stock")
        self.assertEqual(changed[0]["role"], "manager")
        self.assertNotIn(second, json.dumps(changed))
        removed, nothing = accounts.change(changed, "delete", id=ident)
        self.assertIsNone(nothing)
        self.assertEqual(removed, [])
        self.assertEqual(accounts.boxes(report(), removed), {})

    def test_validation(self):
        records, _ = accounts.change([], "create", name="Мария", role="analyst")
        for kwargs in (dict(name="  МАРИЯ  "), dict(name="\t"), dict(name=["text"]),
                       dict(name="a" * 65), dict(name="A", role="owner")):
            with self.assertRaises(SafeError):
                accounts.change(records, "create", **{"role": "stock", **kwargs})
        for action in ("drop", "delete", "role", "reset"):
            with self.assertRaises(SafeError):
                accounts.change(records, action, id="unknown", role="manager")
        with self.assertRaises(SafeError):
            accounts.change(records, "role", id=records[0]["id"], role="owner")
        with self.assertRaises(SafeError):
            accounts.boxes(report(), [dict(records[0], role="owner")])
        for n in range(1, accounts.MAX_ACCOUNTS):
            records, _ = accounts.change(records, "create", name=f"Магазин {n}", role="manager")
        with self.assertRaises(SafeError):
            accounts.change(records, "create", name="Ещё один", role="manager")

    def test_separate_payloads_and_role_boundaries(self):
        records = []
        keys = {}
        for role in ("stock", "manager", "analyst"):
            records, keys[role] = accounts.change(records, "create", name="Пользователь " + role, role=role)
        data = report()
        original = deepcopy(data)
        boxes = accounts.boxes(data, records)
        self.assertEqual(data, original)
        self.assertEqual(set(boxes), {v.split("-")[1] for v in keys.values()})
        public = json.dumps(boxes, ensure_ascii=False)
        for role, key in keys.items():
            self.assertNotIn(key, public)
            self.assertNotIn("Пользователь", public)
            box = boxes[key.split("-")[1]]
            self.assertEqual(set(box), {"salt", "iv", "rounds", "cipher"})
            decoded = unlock(box, key)
            self.assertEqual(decoded["access"], dict(role=role, name="Пользователь " + role))
            self.assertNotIn("owner-only", json.dumps(decoded))
            self.assertEqual(decoded["stockDates"], dict(WB=data["start"], Ozon=data["end"]))
            if role == "analyst":
                self.assertEqual(decoded["rows"], original["rows"])
                self.assertEqual(decoded["items"][0]["unit"], 340)
                self.assertEqual(decoded["extra"]["credit"], original["extra"]["credit"])
                continue
            expected = {"start", "end", "items", "stockDates", "updatedAt", "access"}
            self.assertEqual(set(decoded["items"][0]), {"m", "id", "n", "t", "stock", "fbo", "fbs", "archive"})
            if role == "manager":
                expected.add("rows")
                self.assertEqual(decoded["rows"], [original["rows"][0][:6]])
            self.assertEqual(set(decoded), expected)
        with self.assertRaises(InvalidTag):
            unlock(boxes[keys["analyst"].split("-")[1]], keys["manager"])

    def test_separate_access_with_same_role(self):
        users, first = accounts.change([], "create", role="stock", name="Тест А")
        users, second = accounts.change(users, "create", role="stock", name="Тест Б")
        updated, new_key = accounts.change(users, "role", id=users[0]["id"], role="manager")
        boxes = accounts.boxes(report(), updated)
        self.assertNotIn(first.split("-")[1], boxes)
        self.assertEqual(unlock(boxes[new_key.split("-")[1]], new_key)["access"]["role"], "manager")
        self.assertEqual(unlock(boxes[second.split("-")[1]], second)["access"]["name"], "Тест Б")

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_storage_and_failed_replace(self):
        with TemporaryDirectory(dir=build.ROOT) as folder:
            target = Path(folder) / "team.dpapi"
            with patch.object(accounts, "FILE", target):
                self.assertEqual(accounts.read(), [])
                staff, key = accounts.change([], "create", role="analyst", name="Тестовое имя")
                accounts.save(staff)
                self.assertEqual(accounts.read(), staff)
                protected = target.read_bytes()
                self.assertNotIn(key.encode(), protected)
                self.assertNotIn(staff[0]["name"].encode(), protected)
                with patch.object(os, "replace", side_effect=OSError), self.assertRaises(SafeError):
                    accounts.save([])
                self.assertEqual(accounts.read(), staff)
                self.assertEqual(list(target.parent.iterdir()), [target])
                target.write_bytes(b"corrupt")
                with self.assertRaises(SafeError):
                    accounts.read()
