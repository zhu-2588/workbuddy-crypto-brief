import io
import sys
import unittest
import tempfile
from xml.etree import ElementTree
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import brief
import market_card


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
            "https://data-api.binance.vision/api/v3/klines?symbol=SOLUSDT&interval=1d&timeZone=8&limit=31"])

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

    def hours(self, count):
        return [[self.start + i*brief.HOUR, "100", "105", "88", "94", "1",
                 self.start + (i+1)*brief.HOUR-1] for i in range(count)]

    def test_minimum_card_and_snapshot(self):
        q = self.fetch()
        with patch("brief.read_json", return_value=self.hours(1)):
            url, candles = brief.hourly(q)
        self.assertIn("interval=1h", url)
        self.assertEqual(candles[-1][3], q.last)
        svg = market_card.draw(q, candles, brief.price)
        ElementTree.fromstring(svg)
        self.assertIn("首个小时", svg)
        self.assertIn(market_card.GREEN, svg)
        self.assertIn(market_card.RED, svg)
        self.assertNotIn("NaN", svg)

    def test_missing_or_duplicate_hour(self):
        self.ticker["closeTime"] += brief.HOUR
        self.clock.return_value += 3600
        q = self.fetch()
        for series in (self.hours(1), self.hours(1)*2, []):
            with patch("brief.read_json", return_value=series):
                with self.assertRaises(brief.MarketError):
                    brief.hourly(q)
        with patch("brief.read_json", return_value=[]):
            output = brief.illustrated(q)
            self.assertIn("90.00 USDT", output)
            self.assertIn("图表不可用", output)

    def test_report_and_real_hour_count(self):
        self.ticker["closeTime"] += 23 * brief.HOUR
        self.clock.return_value += 23*3600
        for days in [7, 30]:
            t = self.start - days * brief.DAY
            self.bars.insert(0, [t, "95", "105", "88", "100", "1", t+brief.DAY-1])
        q = self.fetch()
        self.assertEqual(q.history, ((7, -10), (30, -10)))
        ratio = {"symbol": "SOLBTC", "closeTime": self.ticker["closeTime"], "lastPrice": "0.00123"}
        with tempfile.TemporaryDirectory() as d:
            with patch("market_card.mkdtemp", return_value=d), patch("brief.read_json", side_effect=[self.hours(24), ratio]):
                md = brief.illustrated(q)
            svg = (Path(d)/"card.svg").read_text(encoding="utf8")
            html = (Path(d)/"report.html").read_text(encoding="utf8")
            ElementTree.fromstring(svg)
            self.assertEqual(svg.count('class="pt"'), 24)
            self.assertIn(svg, html)
            self.assertIn("0.00123", md)
            self.assertIn("SOLBTC", html)
            self.assertIn("23:00", svg)
            self.assertNotIn("<script", html)

    def test_btc_pair_is_optional(self):
        q = self.fetch()
        with patch("brief.read_json", return_value={"symbol": "SOLBTC", "closeTime": self.now-61000}):
            self.assertIsNone(brief.btc_ratio(q))
        with patch("brief.read_json", return_value={"symbol": "ETHBTC"}):
            self.assertIsNone(brief.btc_ratio(q))

    def test_flat_or_small_values(self):
        for v in ["0.000001234", "5", "123456.78"]:
            n = Decimal(v)
            ticks = market_card.axis([n, n])
            self.assertLess(ticks[0], n)
            self.assertGreater(ticks[-1], n)


if __name__ == "__main__":
    unittest.main()
