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
        with patch("brief.read_json", side_effect=self.okx + [TimeoutError()] * 3) as get:
            with redirect_stdout(out):
                self.assertEqual(brief.main(["SOL", "sol", "BTC"]), 1)
            self.assertEqual(get.call_count, 5)
        self.assertIn("90.00 USDT", out.getvalue())
        self.assertIn("BTC/USDT 暂无", out.getvalue())

    def test_no_invented_prices(self):
        out = io.StringIO()
        with patch("brief.read_json", side_effect=TimeoutError()), redirect_stdout(out):
            self.assertEqual(brief.main(["BTC"]), 1)
        self.assertNotIn("当前价格", out.getvalue())
        self.assertNotIn("支撑", out.getvalue())

    def test_two_sources_unreachable(self):
        prices = [{"pair": "BTC/USD", "market_type": "SPOT"},
                  {"pair": "BTC/USDT", "market_type": "SPOT", "timestamp": self.now // 1000,
                   "last": "105", "open_24": "100", "vwap": "101.2", "volume": "2"}]
        hours = [{"timestamp": self.start // 1000 + i*3600, "open": "100",
                  "high": "110", "low": "97", "close": "105"} for i in range(-24, 1)]
        data = {"data": {"pair": "BTC/USDT", "ohlc": hours}}
        with patch("brief.read_json", side_effect=[TimeoutError(), TimeoutError(), prices, data]):
            q = brief.query("BTC")
            self.assertEqual((q.source, q.last, q.opening, q.rolling), ("Bitstamp", 105, 100, 5))
            self.assertEqual(q.yesterday, (110, 97, 105))
            self.assertIn("约 202.40", brief.single(q))
        with patch("brief.read_json", return_value=prices):
            with self.assertRaises(brief.MarketError):
                brief.ticker("SOL", "Bitstamp")

    def test_missing_hour(self):
        tick = brief.Ticker("BTC", "Bitstamp", self.start + brief.HOUR, 1, 1, 1, "", "")
        with self.assertRaises(brief.MarketError):
            brief.hourly_rows({"data": {"pair": "BTC/USDT", "ohlc": []}}, tick, self.start)

    def test_ticker_without_daily_bars(self):
        out = io.StringIO()
        with patch("brief.read_json", side_effect=[self.ticker, TimeoutError(), TimeoutError(), []]):
            with redirect_stdout(out):
                self.assertEqual(brief.main(["SOL"]), 1)
        self.assertIn("90.00 USDT", out.getvalue())
        self.assertIn("12.50%", out.getvalue())
        self.assertNotIn("今日最高价", out.getvalue())
        self.assertNotIn("支撑位", out.getvalue())

    def test_no_conflicting_partial(self):
        self.ticker["data"][0]["last"] = "106"
        with patch("brief.read_json", side_effect=self.okx + [TimeoutError(), []]):
            with self.assertRaises(brief.Incomplete) as reason:
                brief.query("SOL")
        self.assertIsNone(reason.exception.usable)

    def test_diagnostics_without_raw_errors(self):
        cases = [brief.URLError(brief.socket.gaierror("private")),
                 brief.HTTPError("private", 403, "private", None, None),
                 brief.URLError(brief.ssl.SSLError("private"))]
        out = io.StringIO()
        with patch("brief.read_json", side_effect=cases), redirect_stdout(out):
            self.assertEqual(brief.main(["--check", "BTC"]), 1)
        self.assertIn("DNS", out.getvalue())
        self.assertIn("403", out.getvalue())
        self.assertIn("TLS", out.getvalue())
        self.assertNotIn("private", out.getvalue())


if __name__ == "__main__":
    unittest.main()
