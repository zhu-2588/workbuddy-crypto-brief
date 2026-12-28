import io
import sys
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "crypto-brief" / "scripts"))
import brief


class TestMarket(unittest.TestCase):
    def setUp(self):
        self.start = 1798387200000
        self.now = self.start + 1000000
        self.ticker = {"code": "0", "data": [{
            "instType": "SPOT", "instId": "SOL-USDT", "ts": str(self.now),
            "last": "90", "open24h": "80", "volCcy24h": "123456", "vol24h": "456",
            "high24h": "120", "low24h": "75"}]}
        self.bars = [[self.start, "100", "105", "88", "90", 0, 0, 0, "0"],
                     [self.start - brief.DAY, "99", "110", "80", "95", 0, 0, 0, "1"]]
        self.okx = [self.ticker, {"code": "0", "data": self.bars}]
        self.binance = [{"symbol": "SOLUSDT", "closeTime": self.now, "lastPrice": "90",
                         "openPrice": "80", "quoteVolume": "54321"}, self.bars[::-1]]
        clock = patch("brief.time.time", return_value=self.now / 1000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def fetch(self):
        with patch("brief.read_json", side_effect=self.okx):
            return brief.snapshot("SOL", "OKX")

    def test_beijing_day_and_rolling_are_distinct(self):
        q = self.fetch()
        self.assertEqual((q.today, q.rolling), (-10, Decimal("12.5")))
        self.assertEqual((q.high, q.low, q.turnover), (105, 88, 123456))
        self.assertEqual(q.moment.hour, 0)
        self.assertIn("12.50%", brief.single(q))

    def test_fallback_replaces_whole_snapshot(self):
        with patch("brief.read_json", side_effect=[self.ticker, TimeoutError()] + self.binance) as get:
            q = brief.query("SOL")
            self.assertEqual((q.source, q.turnover, q.opening), ("Binance", 54321, 100))
            self.assertIn("timeZone=8", get.call_args.args[0])

    def test_stale_future_and_midnight(self):
        for delta in (181000, -31000, brief.DAY - 1000000):
            self.clock.return_value = (self.now + delta) / 1000
            with self.assertRaises(ValueError):
                self.fetch()
        self.clock.return_value = self.start / 1000
        self.ticker["data"][0]["ts"] = self.start - 1
        with self.assertRaises(ValueError):
            self.fetch()

    def test_pivots(self):
        q = self.fetch()
        resistance, support = brief.levels(q)
        self.assertEqual([v for v, _ in resistance[1]], [95, 100])
        self.assertEqual([v for v, _ in support[1]], [88, 80])
        self.bars.pop()
        self.assertFalse(self.fetch().yesterday)

    def test_bad_price_and_wrong_symbol(self):
        for bad in ("0", "NaN", "150", "-1", "Infinity"):
            self.ticker["data"][0]["last"] = bad
            with self.assertRaises(ValueError):
                self.fetch()
        self.ticker["data"][0].update(last="90", instId="BTC-USDT")
        with self.assertRaises(ValueError):
            self.fetch()

    def test_input_and_small_prices(self):
        for bad in ("SOL;echo", "../BTC", "BTC/ETH", "USDT", ""):
            with self.assertRaises(ValueError):
                brief.symbol(bad)
        self.assertEqual(brief.symbol("比特币"), "BTC")
        self.assertEqual(brief.symbol("sol/usdt"), "SOL")
        self.assertEqual(brief.price(Decimal("0.00001234")), "0.00001234")

    def test_partial_failure_and_deduplication(self):
        out = io.StringIO()
        with patch("brief.read_json", side_effect=self.okx + [TimeoutError()] * 2) as get:
            with redirect_stdout(out):
                self.assertEqual(brief.main(["SOL", "sol", "BTC"]), 1)
            self.assertEqual(get.call_count, 4)
        self.assertIn("90.00 USDT", out.getvalue())
        self.assertIn("BTC/USDT 暂无", out.getvalue())

    def test_no_invented_prices(self):
        out = io.StringIO()
        with patch("brief.read_json", side_effect=TimeoutError()), redirect_stdout(out):
            self.assertEqual(brief.main(["BTC"]), 1)
        self.assertNotIn("当前价格", out.getvalue())
        self.assertNotIn("支撑", out.getvalue())


if __name__ == "__main__":
    unittest.main()
