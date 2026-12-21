"""Ledger safeguards and optional reconciliation against the owner's local audit."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import ledger
else:
    import ledger


ROOT = Path(__file__).resolve().parents[1]


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.src = ledger.Source(Path("example"), {"errors": [], "warnings": []}, {ledger.START})
        self.coverage = {"date": ledger.START, "finance_loaded": True}
        self.data = {
            "ozon_coverage": [self.coverage],
            "ozon_catalog": [{"brand": "Mimale baby", "skus": ["7"]}],
            "ozon_accruals": [],
            "ozon_unallocated": [],
        }
        self.src.read = self.data.__getitem__

    def test_missing_coverage(self):
        self.coverage["finance_loaded"] = False
        with self.assertRaises(ledger.InvalidExport):
            ledger.load_ozon(self.src)

    def test_duplicate_day(self):
        self.data["ozon_coverage"].append(self.coverage)
        with self.assertRaises(ledger.InvalidExport):
            ledger.load_ozon(self.src)

    def test_duplicate_payment(self):
        payment = {"amount": "-1.00", "currency": "RUB"}
        self.data["ozon_unallocated"] = [{
            "date": ledger.START, "accrual_id": 1, "accrued_category": "NON_ITEM",
            "fees": [{"type_id": 93, "accrued": payment}], "total_amount": payment,
        }] * 2
        with self.assertRaisesRegex(ledger.InvalidExport, "Повтор"):
            ledger.load_ozon(self.src)

    def test_wb_coverage_and_duplicates(self):
        day = ledger.START
        line = dict(reportId=1, rrdId=7, currency="RUB", dateFrom=day, dateTo=day, rrDate=day)
        self.src.meta.update(errors=[], warnings=[], rows={})
        self.data.update(wb_finance_202605=[], wb_unallocated_202605=[])
        with self.assertRaisesRegex(ledger.InvalidExport, "Нет подтверждения"):
            ledger.load_wb(self.src)
        self.data["wb_finance_202605"] = [line, line]
        with patch.object(ledger, "wb_record"):
            with self.assertRaisesRegex(ledger.InvalidExport, "Повтор"):
                ledger.load_wb(self.src)
            self.data["wb_finance_202605"] = [line]
            self.data.update(wb_daily_202605=[dict(line, reportId=2)],
                             wb_daily_unallocated_202605=[])
            self.src.meta["rows"]["wb_daily_202605"] = 1
            with self.assertRaisesRegex(ledger.InvalidExport, "Пересечение"):
                ledger.load_wb(self.src)

    def test_common_cutoff(self):
        later = "2026-05-02"
        wb = ledger.Source(Path("wb"), {}, {ledger.START, later})
        wb.amounts[later, "1"].sold = 3
        wb.preliminary.add(later)
        wb.credit[later][0] = 100
        with patch.object(ledger, "latest", side_effect=[wb, self.src]):
            data = ledger.build(ROOT)
        self.assertEqual(data["end"], ledger.START)
        self.assertFalse(data["rows"])
        self.assertIsNone(data["extra"]["wbPreliminaryFrom"])
        self.assertEqual(data["extra"]["principal"], 0)
        self.assertTrue(data["extra"]["warnings"])

    def test_fallback_to_previous_export(self):
        metadata = dict(market="WB", brand="Mimale Baby", start=ledger.START,
                        end=ledger.START, state="finished", rows={})
        paths = [Path(f"data/WB/{s}/status.json") for s in ["a", "b"]]
        warnings = []
        with (patch.object(Path, "glob", return_value=paths),
              patch.object(Path, "read_text", return_value=json.dumps(metadata)),
              patch.object(ledger, "load_wb", side_effect=[ledger.InvalidExport("Неполная"), None])):
            selected = ledger.latest(ROOT, "WB", warnings)
        self.assertEqual(selected.folder.name, "a")
        self.assertIn("Неполная", warnings[0])


class LocalAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def artifact(name):
            return json.loads((ROOT / "work" / (name + ".json")).read_text(encoding="utf-8"))
        try:
            cls.wb, cls.oz, cls.audit = map(artifact, ("wb", "oz", "prepared"))
        except FileNotFoundError:
            raise unittest.SkipTest("Нет локального контрольного отчёта")
        cls.data = ledger.build(ROOT)
        meta = cls.data["extra"]
        if (cls.wb["source"], cls.oz["source"]) != (meta["wbSource"], meta["ozonSource"]):
            raise unittest.SkipTest("Обновлённые выгрузки отличаются от контрольного отчёта")

    def test_days(self):
        by_day = {}
        for day, market, _, *values in self.data["rows"]:
            totals = by_day.setdefault((day, market), [0] * len(values))
            for i, v in enumerate(values):
                totals[i] += v
        for r in self.wb["daily"]:
            expected = [r["sold"], r["returns"], r["seller"], r["logistics"], r["ads"],
                        r["operating"], r["penalties"] + r["commonPenalties"],
                        r["storage"], r["acquiring"]]
            self.assertEqual([round(x, 2) for x in by_day[r["day"], "WB"]], expected, r["day"])
        for r in self.oz["daily"]:
            expected = [r["sales"], r["returns"], r["seller_price"], -r["logistics"],
                        0, r["net"], -r["errors"], 0, -r["acquiring"]]
            actual = by_day.get((r["date"], "Ozon"), [0] * len(expected))
            self.assertEqual([round(x, 2) for x in actual], expected, r["date"])

    def test_sku_and_totals(self):
        items = {(x["m"], x["id"]): x for x in self.audit["items"]}
        direct = {}
        for market, code in (("WB", "w"), ("Ozon", "o")):
            net = cost = 0
            for _, mp, sku, sold, returned, _, _, _, operating, *_ in self.data["rows"]:
                if mp != market:
                    continue
                net += operating
                if sku:
                    direct[mp, sku] = direct.get((mp, sku), 0) + operating
                    cost += (sold - returned) * (items[mp, sku]["unit"] or 0)
            expected = self.audit[code]["total"]
            self.assertEqual(cost, expected["cogs"])
            self.assertEqual(round(net - cost, 2), expected["result"])
        for key, item in items.items():
            self.assertEqual(round(direct.get(key, 0), 2), item["d"], key)
        for key in ("principal", "interest"):
            self.assertEqual(self.data["extra"][key], self.wb["total"][key])


if __name__ == "__main__":
    unittest.main()
