"""Offline paired seller exports, including the month/weekly/daily boundaries."""
import json
import unittest
from base64 import urlsafe_b64encode
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import ozon_read as oz
import wb_read as wb
from access import MSK, Reader, SafeError
from dashboard_tools import collector, ledger


START = date(2026, 11, 30)
END = date(2026, 12, 7)
NOW = datetime(2026, 12, 8, 8, tzinfo=MSK)
KEY = "unused-test-only-credential"


def demo_token(acc=3, mask=(1 << 30) | (1 << 13) | (1 << 2)):
    fields = json.dumps(dict(acc=acc, s=mask, exp=4102444800)).encode()
    return "demo." + urlsafe_b64encode(fields).decode() + ".test"


def rub(amount):
    return dict(currency="RUB", amount=str(amount))


def wb_row(day):
    row = dict.fromkeys(wb.FIELDS, 0)
    row.update(dateFrom=str(day), dateTo=str(day), rrDate=str(day), reportId=1,
               rrdId=(day - START).days + 1, currency="RUB", nmId=5, brandName="Mimale baby",
               docTypeName="Продажа", sellerOperName="Продажа", quantity=1, forPay=125,
               retailPriceWithDisc=200)
    return row


class CollectorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.logs = []
        self.calls = []
        for module in (wb, collector):
            clock = patch.object(module, "datetime")
            clock.start().now.return_value = NOW
            self.addCleanup(clock.stop)
        self.fake = patch.object(Reader, "call", side_effect=self.reply)
        self.mock = self.fake.start()
        self.addCleanup(self.fake.stop)

    def refresh(self, token=None):
        return collector.collect(self.root, START, END, token or demo_token(), "123", KEY, self.logs.append)

    def reply(self, url, body=None, **kwargs):
        self.calls.append((url, body))
        if url.endswith("/ping"):
            return {"Status": "OK"}
        if url.endswith("/roles"):
            return {"roles": [{"name": "Admin read only"}]}
        if url == wb.FINANCE:
            if body["rrdId"]:
                return None
            if body["period"] == "weekly":
                return [wb_row(START + timedelta(days=n)) for n in range(7)]
            return [wb_row(END)]
        if url == wb.FUNNEL:
            return {"data": {"products": [
                {"product": dict(nmId=5, brandName="Mimale Baby", stocks=dict(wb=3, mp=0)),
                 "statistic": {"selected": {"period": body["selectedPeriod"], "orderCount": 4}}}
            ], "currency": "RUB"}}
        if url == oz.ATTR:
            if body["filter"]["visibility"] == "ARCHIVED":
                return {"result": []}
            return {"result": [{"id": 9, "attributes": [
                {"id": 31, "values": [{"value": "Mimale Baby"}]}]}]}
        if url == oz.INFO:
            return {"items": [{"id": 9, "sku": 89, "price": "2500", "min_price": "2100",
                               "stocks": {"stocks": []}, "statuses": {"is_created": True,
                                                                     "status_name": "ok"}}]}
        if url == oz.TYPES:
            return {"accrual_types": [{"id": 1}]}
        if url == oz.DAY:
            p = dict(sku=89, quantity=1, commission=dict(
                seller_price=rub(100), sale_price=rub(100), commission=rub(-40),
                coinvestment=rub(0), bonus=rub(0)))
            products = [p, {"sku": 123}] if body["date"] == str(END) else [p]
            return {"accruals": [dict(accrual_id=body["date"], total_amount=rub(60),
                                      posting={"products": products})]}
        if url == oz.ANALYTICS:
            return {"result": {"data": [{"dimensions": [{"id": 89}, {"id": body["date_from"]}],
                                         "metrics": [300, 3]}]}}
        self.fail("Unexpected method")

    def test_paired_window_and_privacy(self):
        data, folder, oz_folder = self.refresh()
        self.assertEqual((data["start"], data["end"]), (str(START), str(END)))
        self.assertEqual(len(data["rows"]), 16)
        self.assertEqual(data["extra"]["mixedDays"], [[str(END), 1, 60.0]])
        self.assertEqual(data["extra"]["wbPreliminaryFrom"], str(END))
        self.assertEqual({b["selectedPeriod"]["start"] for u, b in self.calls if u == wb.FUNNEL},
                         {"2026-11-01", "2026-12-01"})
        self.assertEqual(min(b["date_from"] for u, b in self.calls if u == oz.ANALYTICS), "2026-11-01")
        for path in (folder, oz_folder):
            meta = json.loads((path / "status.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["start"], str(START))
            self.assertEqual(meta["end"], str(END))
            self.assertEqual(meta["state"], "finished")
        card = json.loads((oz_folder / "ozon_catalog.jsonl").read_text(encoding="utf-8"))
        self.assertEqual([card[k] for k in ("min_price", "is_created", "status_name")],
                         ["2100", True, "ok"])
        rendered = str(self.logs) + "".join(p.read_text(encoding="utf-8")
                                          for p in self.root.rglob("*") if p.is_file())
        self.assertNotIn(KEY, rendered)
        self.assertNotIn(demo_token(), rendered)

    def test_no_partial_data_or_previous_fallback(self):
        self.refresh()

        def delayed(url, body=None, **kwargs):
            if url == wb.FINANCE and body["period"] == "daily":
                return None
            return self.reply(url, body, **kwargs)

        self.mock.side_effect = delayed
        with self.assertRaisesRegex(ledger.InvalidExport, "Нет подтверждения финансов WB"):
            self.refresh()

    def test_failed_analytics(self):
        def outage(url, body=None, **kwargs):
            if url == oz.ANALYTICS:
                raise ValueError(KEY)
            return self.reply(url, body, **kwargs)

        self.mock.side_effect = outage
        with self.assertRaisesRegex(SafeError, "Ozon orders") as error:
            self.refresh()
        self.assertNotIn(KEY, str(error.exception))

    def test_missing_stocks_and_wrong_funnel(self):
        for endpoint in (oz.INFO, wb.FUNNEL):
            def missing(url, *args, **kwargs):
                result = self.reply(url, *args, **kwargs)
                if url == endpoint == oz.INFO:
                    result["items"][0].pop("stocks")
                if url == endpoint == wb.FUNNEL:
                    result["data"]["currency"] = "USD"
                return result
            self.mock.side_effect = missing
            with self.assertRaises(ledger.InvalidExport):
                self.refresh()

    def test_offline_preflight(self):
        for token in (demo_token(acc=1), demo_token(mask=1 << 30), demo_token(mask=1 << 13)):
            with self.assertRaises(SafeError):
                self.refresh(token)
        self.mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
