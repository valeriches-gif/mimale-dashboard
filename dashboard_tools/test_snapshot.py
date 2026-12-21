import unittest
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from access import SafeError
from . import snapshot, build, publish


def sample(start, end):
    return dict(start=start, end=end, rows=[
        [end, m, "123", 1, 0, 100, 0, 0, 50, 0, 0, 0] for m in ("WB", "Ozon")
    ], extra=dict(wbEnd=end, ozonEnd=end, warnings=[], wbPreliminaryFrom=None,
                  credit=[[end, 10, 1]], mixedDays=[[end, 1, -3]]))


class Snapshots(unittest.TestCase):
    def test_overlap_once(self):
        data = sample("2026-05-01", "2026-11-02")
        old = sample("2026-11-30", "2026-12-18")
        fresh = sample("2026-11-30", "2026-12-20")
        for update in (old, fresh, fresh):
            data["end"] = max(data["end"], update["start"])
            snapshot.merge(data, update, update["end"])
        self.assertEqual(len(data["rows"]), 4)
        self.assertEqual(data["extra"]["principal"], 20)
        self.assertEqual(data["extra"]["interest"], 2)
        self.assertEqual(data["extra"]["mixedCount"], 2)
        self.assertEqual(data["extra"]["mixedAmount"], -6)
        self.assertEqual(data["extra"]["ozonFirst"], "2026-11-02")
        self.assertEqual(snapshot.window(data, date(2026, 12, 21)), date(2026, 11, 30))

    def test_reject_gap_and_duplicate(self):
        data = sample("2026-05-01", "2026-12-18")
        for issue in ("gap", "duplicate", "warning", "shorter"):
            fresh = sample("2026-11-30", "2026-12-20")
            if issue == "gap":
                fresh["start"] = "2026-12-20"
            if issue == "duplicate":
                fresh["rows"].append(fresh["rows"][0])
            if issue == "warning":
                fresh["extra"]["warnings"].append("partial")
            if issue == "shorter":
                fresh["extra"]["wbEnd"] = "2026-12-19"
            with self.assertRaises(SafeError):
                snapshot.merge(deepcopy(data), fresh, fresh["end"])

    def test_unknown_cost(self):
        data = sample("2026-05-01", "2026-12-18")
        items = {("WB", "123"): {"unit": 12}, ("Ozon", "123"): {}}
        with self.assertRaises(SafeError):
            snapshot._costs(data, items, {})
        snapshot._costs(data, items, {"Ozon:123": 42})
        self.assertEqual(items["Ozon", "123"]["unit"], 42)

    def test_web_only_sealed(self):
        data = sample("2026-05-01", "2026-12-18")
        data["unique"] = "private-test-value"
        secret = b"temporary-example-phrase"
        page, local = snapshot.render(data, secret, members=[])
        self.assertNotIn(data["unique"], page)
        self.assertNotIn(secret.decode(), page)
        with self.assertRaises(SafeError):
            publish.prepare(local, "unused")
        with TemporaryDirectory(dir=build.ROOT) as folder:
            path = Path(folder) / "index.html"
            build.save(path, page)
            self.assertEqual(snapshot.open_report(path, secret), data)
            with self.assertRaises(SafeError):
                snapshot.open_report(path, b"wrong")

    def test_price_dates_independent(self):
        d = {"prices": {"date": "2026-12-19", "rows": [dict(id="1", stage="live", seller=2900, limit=2700)]},
             "extra": {"warnings": []}}
        items = {("Ozon", "1"): {"fbo": 3, "fbs": 1}}
        cards = {"1": {"price": "2950", "currency_code": "RUB"}}
        d["prices"]["rows"].append(dict(id="2", stage="ready", seller=2900, limit=2700))
        snapshot._prices(d, items, cards, "2026-12-20")
        self.assertEqual(d["prices"]["rows"][1]["priceDate"], "2026-12-19")
        r = d["prices"]["rows"][0]
        self.assertEqual((r["seller"], r["limit"], r["limitDate"]), (2950, 2700, "2026-12-19"))
        cards["1"]["min_price"] = "0.00"
        snapshot._prices(d, items, cards, "2026-12-21")
        self.assertIsNone(r["limit"])
        self.assertEqual(r["previous"], [2900, 2700])
        self.assertEqual(r["limitDate"], "2026-12-21")

    @patch("dashboard_tools.publish.git", return_value="wrong")
    def test_remote_guard(self, git):
        with self.assertRaises(SafeError):
            publish.check()
        self.assertFalse(any(c.args[0] == "push" for c in git.call_args_list))
