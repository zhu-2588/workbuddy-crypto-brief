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
        self.ticker = {"symbol": "SOLUSDT", "closeTime": self.now, "lastPrice": "90",
                       "openPrice": "80", "quoteVolume": "54321", "volume": "456",
                       "highPrice": "120", "lowPrice": "75"}
        self.bars = [[self.start - brief.DAY, "99", "110", "80", "95", "1", self.start - 1],
                     [self.start, "100", "105", "88", "90", "1", self.start + brief.DAY - 1]]
        self.binance = [self.ticker, self.bars]
        clock = patch("brief.time.time", return_value=self.now / 1000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def fetch(self):
        with patch("brief.read_json", side_effect=self.binance):
            return brief.query("SOL")

    def test_beijing_day_and_rolling_are_distinct(self):
        q = self.fetch()
        self.assertEqual((q.today, q.rolling), (-10, Decimal("12.5")))
        self.assertEqual((q.high, q.low, q.turnover), (105, 88, 54321))
        self.assertEqual(q.moment.hour, 0)
        self.assertIn("12.50%", brief.single(q))

    def test_only_official_market_data_urls(self):
        with patch("brief.read_json", side_effect=self.binance) as get:
            brief.query("SOL")
        self.assertEqual([c.args[0] for c in get.call_args_list], [
            "https://data-api.binance.vision/api/v3/ticker/24hr?symbol=SOLUSDT",
            "https://data-api.binance.vision/api/v3/klines?symbol=SOLUSDT&interval=1d&timeZone=8&limit=2"])

    def test_stale_future_and_midnight(self):
        for delta in (181000, -31000, brief.DAY - 1000000):
            self.clock.return_value = (self.now + delta) / 1000
            with self.assertRaises(ValueError):
                self.fetch()
        self.clock.return_value = self.start / 1000
        self.ticker["closeTime"] = self.start - 1
        with self.assertRaises(ValueError):
            self.fetch()

    def test_pivots(self):
        q = self.fetch()
        resistance, support = brief.levels(q)
        self.assertEqual([v for v, _ in resistance[1]], [95, 100])
        self.assertEqual([v for v, _ in support[1]], [88, 80])
        self.bars.pop(0)
        self.assertFalse(self.fetch().yesterday)

    def test_bad_price_and_wrong_symbol(self):
        for bad in ("0", "NaN", "150", "-1", "Infinity"):
            self.ticker["lastPrice"] = bad
            with self.assertRaises(ValueError):
                self.fetch()
        self.ticker.update(lastPrice="90", symbol="BTCUSDT")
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
        with patch("brief.read_json", side_effect=self.binance + [TimeoutError()]) as get:
            with redirect_stdout(out):
                self.assertEqual(brief.main(["SOL", "sol", "BTC"]), 1)
            self.assertEqual(get.call_count, 3)
        self.assertIn("90.00 USDT", out.getvalue())
        self.assertIn("BTC/USDT 暂无", out.getvalue())

    def test_no_invented_prices(self):
        out = io.StringIO()
        with patch("brief.read_json", side_effect=TimeoutError()), redirect_stdout(out):
            self.assertEqual(brief.main(["BTC"]), 1)
        self.assertNotIn("当前价格", out.getvalue())
        self.assertNotIn("支撑", out.getvalue())

    def test_single_timeout_retry(self):
        with patch("brief.time.sleep"), patch("brief.request_json", side_effect=[
                brief.URLError(TimeoutError()), self.ticker, self.bars]) as get:
            self.assertEqual(brief.query("SOL").last, 90)
            self.assertEqual(get.call_count, 3)
        with patch("brief.time.sleep"), patch("brief.request_json", side_effect=TimeoutError()) as get:
            with self.assertRaises(brief.Incomplete):
                brief.query("SOL")
            self.assertEqual(get.call_count, 2)

    def test_invalid_daily_period(self):
        self.bars[1][6] = self.start
        with self.assertRaises(brief.Incomplete) as case:
            self.fetch()
        self.assertEqual(case.exception.usable.last, 90)

    def test_no_retry_on_rejection(self):
        for status in (403, 429, 451):
            with patch("brief.request_json", side_effect=brief.HTTPError("private", status, "", None, None)) as get:
                with self.assertRaises(brief.Incomplete):
                    brief.query("SOL")
                self.assertEqual(get.call_count, 1)

    def test_ticker_without_daily_bars(self):
        out = io.StringIO()
        with patch("brief.read_json", side_effect=[self.ticker, TimeoutError()]):
            with redirect_stdout(out):
                self.assertEqual(brief.main(["SOL"]), 1)
        self.assertIn("90.00 USDT", out.getvalue())
        self.assertIn("12.50%", out.getvalue())
        self.assertNotIn("今日最高价", out.getvalue())
        self.assertNotIn("支撑位", out.getvalue())

    def test_no_conflicting_partial(self):
        self.ticker["lastPrice"] = "106"
        with patch("brief.read_json", side_effect=self.binance):
            with self.assertRaises(brief.Incomplete) as reason:
                brief.query("SOL")
        self.assertIsNone(reason.exception.usable)

    def test_diagnostics_without_raw_errors(self):
        cases = [brief.URLError(brief.socket.gaierror("private")),
                 brief.HTTPError("private", 403, "private", None, None),
                 brief.URLError(brief.ssl.SSLError("private"))]
        out = io.StringIO()
        with patch("brief.read_json", side_effect=cases), redirect_stdout(out):
            for _ in cases:
                self.assertEqual(brief.main(["--check", "BTC"]), 1)
        self.assertIn("DNS", out.getvalue())
        self.assertIn("403", out.getvalue())
        self.assertIn("TLS", out.getvalue())
        self.assertNotIn("private", out.getvalue())


if __name__ == "__main__":
    unittest.main()
