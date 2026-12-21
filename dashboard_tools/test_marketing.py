import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from access import Reader
from dashboard_tools.marketing import update


class MarketingTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.log = []
        self.data = dict(end="2026-12-20", baseline="2026-12-18",
                         items=[dict(m="WB", id="123")],
                         flow=[dict(period="2026-12", orders=9)],
                         detail=[], campaigns=[], placements=[],
                         review=[dict(n=5), None],
                         ozorders=[dict(label="2026-12-01 / 2026-12-18", units=3, amount=27)])
        self.day(20)

    def write(self, name, rows):
        (self.root / (name + ".jsonl")).write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def day(self, last):
        self.data["end"] = f"2026-12-{last:02}"
        days = [f"2026-12-{d:02}" for d in range(1, last+1)]
        self.write("ozon_order_coverage", [dict(date=d, orders_loaded=True) for d in days])
        self.write("ozon_orders", [dict(date=d, sku="22", ordered_units=1,
                                       ordered_amount=3.01) for d in days])
        period = dict(start=days[0], end=days[-1])
        self.flow = dict(currency="RUB", product=dict(nmId=123), requestedPeriod=period,
                         selected=dict(period=period, openCount=200, cartCount=50, orderCount=20,
                                       orderSum=2000, buyoutCount=12, buyoutSum=1200, cancelCount=4))
        self.write("wb_funnel_202612", [self.flow])

    def api(self, url, **kwargs):
        if "/adverts?" in url:
            return {"adverts": [{"advertId": 44, "nms": [{"nmId": 123}]}]}
        if "/fullstats?" in url:
            query = parse_qs(urlsplit(url).query)
            self.assertEqual(query["beginDate"], ["2026-12-01"])
            self.assertEqual(query["endDate"], [self.data["end"]])
            return {"rows": [dict(currency="RUB", nmId=123, advertId=44, placement="search",
                                  conversionType="direct", orders=2, sumPrice=200, sum=20,
                                  views=500, clicks=10, date=self.data["end"])]}
        if "/feedbacks" in url:
            return {"data": {"feedbacks": [
                dict(id="unique", createdDate="2026-12-01T04:05:06Z",
                     productDetails=dict(nmId=123), productValuation=2, text="размер private")]}}
        raise ValueError()

    def refresh(self, auth=True):
        with patch("dashboard_tools.marketing.check_wb", return_value=(1 << 6) | (1 << 7)), \
                patch.object(Reader, "call", side_effect=self.api), patch.object(Reader, "wait"):
            update(self.data, self.root, self.root, "fake" if auth else "", self.log.append)

    def test_complete_repeated(self):
        self.refresh()
        self.refresh()
        data = self.data
        self.assertEqual(data["baseline"], "2026-12-18")
        self.assertEqual(set(data["marketingDates"].values()), {"2026-12-20"})
        self.assertEqual(len(data["flow"]), 2)
        self.assertEqual(data["flow"][0]["orders"], 9)
        self.assertEqual(data["flow"][-1]["pending"], 4)
        self.assertEqual(data["detail"][0]["ad_drr"], .1)
        self.assertEqual(data["campaigns"][0]["ad_drr_direct"], .1)
        self.assertEqual(data["placements"][0]["ad_ctr"], .02)
        self.assertEqual(data["review"][0]["unanswered"], 1)
        self.assertNotIn("private", str(data))
        self.assertEqual(len(data["ozorders"]), 2)
        self.assertEqual(data["ozorders"][-1]["bySku"], [dict(id="22", units=20, amount=60.2)])

    def test_keep_ads_and_ozon_when_incomplete(self):
        self.refresh()
        self.day(21)
        self.write("ozon_order_coverage", [dict(date=self.data["end"], orders_loaded=True)])
        self.refresh(auth=False)
        data = self.data
        self.assertEqual(data["marketingDates"]["wbFunnel"], "2026-12-21")
        self.assertEqual(data["marketingDates"]["wbAds"], "2026-12-20")
        self.assertEqual(data["marketingDates"]["wbReviews"], "2026-12-20")
        self.assertEqual(data["marketingDates"]["ozOrders"], "2026-12-20")
        self.assertEqual(data["flow"][-2]["ads"], 20)
        self.assertIsNone(data["flow"][-1]["ads"])
        self.day(22)
        self.refresh()
        self.assertEqual(len(data["flow"]), 2)
        self.assertEqual(data["ozorders"][-1]["units"], 22)
        self.assertEqual(len(data["ozorders"]), 2)

    def test_no_partial_data_on_invalid_currencies_and_empty_orders(self):
        self.flow["currency"] = "USD"
        self.write("wb_funnel_202612", [self.flow])
        self.write("ozon_orders", [])
        self.refresh(auth=False)
        self.assertEqual(set(self.data["marketingDates"].values()), {"2026-12-18"})
        self.assertEqual(len(self.data["flow"]), 1)
        self.assertEqual(len(self.data["ozorders"]), 1)


if __name__ == "__main__":
    unittest.main()
