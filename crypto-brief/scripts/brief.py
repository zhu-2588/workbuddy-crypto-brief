"""Read-only USDT spot market snapshots. Python 3.9+, standard library only."""
import json
import re
import socket
import ssl
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

BJ = timezone(timedelta(hours=8))
DAY = 86_400_000
HOUR = 3_600_000
SOURCES = ("OKX", "Binance", "Bitstamp")
ALIASES = {"比特币": "BTC", "以太坊": "ETH", "索拉纳": "SOL", "狗狗币": "DOGE",
           "BITCOIN": "BTC", "ETHEREUM": "ETH", "SOLANA": "SOL", "DOGECOIN": "DOGE"}
NAMES = {"BTC": "比特币（BTC）", "ETH": "以太坊（ETH）", "SOL": "SOL（Solana）",
         "DOGE": "狗狗币（DOGE）"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class MarketError(ValueError):
    """Locally defined diagnostic safe to show without exposing raw server text."""


class Inconsistent(MarketError):
    """Conflicting sources within a single snapshot invalidate its ticker."""


def read_json(url):
    req = Request(url, headers={"User-Agent": "WorkBuddy-Crypto-Brief/1.1",
                                "Accept": "application/json"})
    with build_opener(NoRedirect()).open(req, timeout=5) as response:
        raw = response.read(524289)
        if len(raw) > 524288:
            raise MarketError("响应超出大小限制")
        return json.loads(raw)


def symbol(text):
    code = text.strip().upper()
    code = ALIASES.get(code, code)
    if code != "USDT":
        code = re.sub(r"[-/]?USDT$", "", code)
    if not re.fullmatch(r"[A-Z0-9]{1,20}", code) or code == "USDT":
        raise ValueError("请提供币种代码，例如 BTC、ETH 或 SOL。")
    return code


def number(raw, zero=False):
    if not re.fullmatch(r"[0-9]{1,20}(?:\.[0-9]{1,24})?", str(raw)):
        raise MarketError("数值格式异常")
    n = Decimal(str(raw))
    if not zero and not n:
        raise MarketError("缺少有效价格")
    return n


@dataclass(frozen=True)
class Snapshot:
    code: str
    source: str
    moment: datetime
    last: Decimal
    opening: Decimal
    high: Decimal
    low: Decimal
    prior: Decimal
    turnover: Decimal
    yesterday: tuple
    ticker_url: str
    bars_url: str

    @property
    def today(self):
        return (self.last / self.opening - 1) * 100

    @property
    def rolling(self):
        return (self.last / self.prior - 1) * 100


@dataclass(frozen=True)
class Ticker:
    code: str
    source: str
    ts: int
    last: Decimal
    prior: Decimal
    turnover: Decimal
    ticker_url: str
    bars_url: str

    def midnight(self):
        now = int(time.time() * 1000)
        midnight = (self.ts + 8*HOUR) // DAY * DAY - 8*HOUR
        if not -30000 <= now - self.ts <= 180000 or not midnight <= now < midnight + DAY:
            raise MarketError("报价过期、跨日或本机时钟异常")
        return midnight


def ticker(code, source):
    if source == "OKX":
        pair = code + "-USDT"
        base = "https://www.okx.com/api/v5/market/"
        url = base + "ticker?instId=" + pair
        bars = base + "candles?instId=" + pair + "&bar=1D&limit=2"
        result = read_json(url)
        if result["code"] != "0":
            raise MarketError("无有效报价，请核对交易对")
        t = result["data"][0]
        if t["instType"] != "SPOT" or t["instId"] != pair:
            raise MarketError("交易对不匹配")
        ts, last = int(t["ts"]), number(t["last"])
        prior, turnover = number(t["open24h"]), number(t["volCcy24h"], True)
    elif source == "Binance":
        pair = code + "USDT"
        base = "https://api.binance.com/api/v3/"
        url = base + "ticker/24hr?symbol=" + pair
        bars = base + "klines?symbol=" + pair + "&interval=1d&timeZone=8&limit=2"
        t = read_json(url)
        if t["symbol"] != pair:
            raise MarketError("交易对不匹配")
        ts, last = int(t["closeTime"]), number(t["lastPrice"])
        prior, turnover = number(t["openPrice"]), number(t["quoteVolume"], True)
    else:
        base = "https://www.bitstamp.net/api/v2/"
        url = base + "ticker/"
        bars = base + "ohlc/" + code.lower() + "usdt/?step=3600&limit=48"
        # Unknown symbols can return the entire market list. Always match explicitly.
        quotes = read_json(url)
        if not isinstance(quotes, list):
            raise MarketError("行情列表格式异常")
        t = next((x for x in quotes if isinstance(x, dict) and x.get("market_type") == "SPOT"
                  and x.get("pair") == code + "/USDT"), None)
        if not t:
            raise MarketError("未提供此 USDT 现货交易对")
        ts, last = int(t["timestamp"]) * 1000, number(t["last"])
        prior = number(t["open_24"])
        turnover = number(t["volume"], True) * number(t["vwap"])
    return Ticker(code, source, ts, last, prior, turnover, url, bars)


def hourly_rows(result, tick, midnight):
    data = result["data"]
    if data["pair"] != tick.code + "/USDT":
        raise Inconsistent("小时线交易对不匹配")
    hours = {}
    for row in data["ohlc"]:
        stamp = int(row["timestamp"]) * 1000
        if stamp in hours or stamp % HOUR:
            raise MarketError("小时线时间重复或错位")
        hours[stamp] = row

    def aggregate(start, end):
        group = [hours.get(stamp) for stamp in range(start, end, HOUR)]
        if not group or None in group:
            return None
        candles = [tuple(number(row[k]) for k in ("open", "high", "low", "close"))
                   for row in group]
        if any(not l <= min(o, c) <= max(o, c) <= h for o, h, l, c in candles):
            raise MarketError("小时线高低价异常")
        return [start, candles[0][0], max(x[1] for x in candles),
                min(x[2] for x in candles), candles[-1][3]]

    today = aggregate(midnight, tick.ts + 1)
    if not today:
        raise MarketError("今日小时线不完整")
    rows = {midnight: today}
    yesterday = aggregate(midnight - DAY, midnight)
    if yesterday:
        rows[midnight - DAY] = yesterday
    return rows


def complete(tick):
    result = read_json(tick.bars_url)
    midnight = tick.midnight()
    if tick.source == "Bitstamp":
        rows = hourly_rows(result, tick, midnight)
    else:
        if tick.source == "OKX":
            if result["code"] != "0":
                raise MarketError("无日线")
            result = result["data"]
        rows = {int(row[0]): row for row in result}
    if midnight not in rows:
        raise MarketError("缺少北京时间今日日线")
    opening, high, low, close = map(number, rows[midnight][1:5])
    if not low <= min(opening, close, tick.last) <= max(opening, close, tick.last) <= high:
        raise Inconsistent("行情与日线不一致")
    yesterday = ()
    if midnight - DAY in rows:
        prev = rows[midnight - DAY]
        h, l, c = map(number, prev[2:5])
        if l <= c <= h and (tick.source != "OKX" or prev[8] == "1"):
            yesterday = (h, l, c)
    return Snapshot(tick.code, tick.source, datetime.fromtimestamp(tick.ts / 1000, BJ),
                    tick.last, opening, high, low, tick.prior, tick.turnover, yesterday,
                    tick.ticker_url, tick.bars_url)


def snapshot(code, source):
    tick = ticker(code, source)
    tick.midnight()
    return complete(tick)


def diagnostic(exc):
    if isinstance(exc, HTTPError):
        exc.close()
        note = {400: "请求或交易对无效", 403: "访问被拒绝", 429: "请求超限",
                451: "服务受限"}.get(exc.code, "接口响应异常")
        return f"HTTP {exc.code} {note}"
    if isinstance(exc, URLError):
        exc = exc.reason
    if isinstance(exc, MarketError):
        return str(exc)
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "连接或读取超时"
    if isinstance(exc, socket.gaierror):
        return "DNS 解析失败"
    if isinstance(exc, ssl.SSLError):
        return "TLS 握手或证书验证失败"
    if isinstance(exc, PermissionError):
        return "网络访问权限不足"
    if isinstance(exc, (json.JSONDecodeError, UnicodeError)):
        return "未返回有效 JSON"
    if isinstance(exc, (OSError, HTTPException, str)):
        return "网络连接异常"
    return "数据字段缺失或格式异常"


class Incomplete(MarketError):
    def __init__(self, reasons, usable):
        super().__init__("，".join(reasons))
        self.usable = usable


def query(code, diagnose=False):
    reasons, partial = [], []
    found = None
    for source in SOURCES:
        tick = None
        stage = "报价"
        try:
            tick = ticker(code, source)
            tick.midnight()
            stage = "日线" if source != "Bitstamp" else "小时线"
            quote = complete(tick)
        except (OSError, HTTPException, KeyError, IndexError, TypeError, ValueError,
                InvalidOperation, OverflowError) as exc:
            reason = diagnostic(exc)
            if stage != "报价" and not isinstance(exc, Inconsistent):
                partial.append(tick)
            reasons.append(f"{source} {stage}：{reason}")
            if diagnose:
                print(f"- {source} · {stage}：{reason}")
        else:
            if not diagnose:
                return quote
            print(f"- {source} · 报价和日内数据校验通过（{quote.moment:%H:%M:%S} 北京时间）")
            found = found or quote
    if found:
        return found
    for tick in partial:
        try:
            tick.midnight()
        except MarketError:
            continue
        raise Incomplete(reasons, tick)
    raise Incomplete(reasons, None)


def price(value):
    # Keep at least two decimals and retain precision for small-denomination assets.
    places = max(2, 3 - value.adjusted())
    integer, fraction = f"{value:,.{places}f}".split(".")
    return integer + "." + fraction.rstrip("0").ljust(2, "0")


def percent(n):
    rounded = n.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if not rounded:
        return "0.00%"
    return ("🟢 " if rounded > 0 else "🔴 ") + f"{rounded:+.2f}%"


def amount(n, source=""):
    prefix = "约 " if source == "Bitstamp" else ""
    for unit, suffix in ((100000000, " 亿"), (10000, " 万"), (1, "")):
        if n >= unit or unit == 1:
            return f"{prefix}{n / unit:,.2f}{suffix} USDT"


def levels(q):
    candidates = [(q.high, "今日高点"), (q.low, "今日低点"), (q.opening, "今日开盘")]
    if q.yesterday:
        h, l, c = q.yesterday
        p = (h + l + c) / 3
        candidates.extend([(p, "枢轴点 P"), (2*p-l, "R1"), (p+h-l, "R2"),
                           (2*p-h, "S1"), (p-h+l, "S2")])
    result = []
    seen = {price(q.last)}
    for direction, label in ((1, "压力"), (-1, "支撑")):
        selected = []
        for value, basis in sorted(candidates, key=lambda item: abs(item[0] - q.last)):
            if value <= 0 or direction * (value - q.last) <= 0 or price(value) in seen:
                continue
            seen.add(price(value))
            selected.append((value, basis))
            if len(selected) == 2:
                break
        result.append((label, selected))
    return result



def links(q):
    if q.source == "Bitstamp":
        return (f"[Bitstamp 现货]({q.ticker_url}) · [小时线]({q.bars_url})"
                "（按北京时间汇总，24 小时成交额按成交量与加权均价估算）")
    return f"[{q.source} 现货]({q.ticker_url}) · [北京时间日线]({q.bars_url})"


def single(q):
    title = NAMES.get(q.code, q.code)
    stamp = q.moment.strftime("%Y-%m-%d %H:%M:%S")
    out = [f"## {title} 今日行情", "", f"截至 {stamp}（北京时间） · {q.source} 现货",
           "", f"**当前价格 {price(q.last)} USDT**", "", "| 行情指标 | 最新数据 |",
           "|---|---:|", f"| 今日涨跌幅 | {percent(q.today)} |",
           f"| 24 小时涨跌幅 | {percent(q.rolling)} |",
           f"| 今日开盘价 | {price(q.opening)} USDT |",
           f"| 今日最高价 | {price(q.high)} USDT |", f"| 今日最低价 | {price(q.low)} USDT |",
           f"| 24 小时成交额（{q.source}） | {amount(q.turnover, q.source)} |", "", "### 短线走势", ""]
    if q.high == q.low:
        out.append("今日高低价相同，暂时看不出日内方向。")
    else:
        pos = (q.last - q.low) / (q.high - q.low)
        zone = "下部" if pos < Decimal("0.33") else "上部" if pos > Decimal("0.67") else "中部"
        move = "低于今日开盘价" if q.today < 0 else "高于今日开盘价" if q.today > 0 else "与今日开盘价持平"
        out.append(f"现价{move}，位于日内区间{zone}，较日内高点回落 {(1-q.last/q.high)*100:.2f}%。")
    refs = levels(q)
    if any(items for _, items in refs):
        out.extend(["", "| 参考位置 | 价格（USDT） | 依据 |", "|---|---:|---|"])
        for label, items in refs:
            for i, (value, basis) in enumerate(items, 1):
                out.append(f"| 第{'一二'[i-1]}{label}位 | {price(value)} | {basis} |")
        out.append("")
        for (label, items), action in zip(refs, ("升破", "跌破")):
            if not items:
                continue
            next_level = (f"下一处{label}参考为 {price(items[1][0])} USDT"
                          if len(items) == 2 else "现有数据没有给出更远的参考位")
            out.append(f"- 若价格{action} {price(items[0][0])} USDT，{next_level}。")
        if q.yesterday:
            out.extend(["", "枢轴点 P 及其衍生位按昨日最高价、最低价和收盘价计算。"
                        "高于现价的参考位列为压力，低于现价的列为支撑。"])
    out.extend(["", links(q)])
    return "\n".join(out)


def comparison(quotes):
    out = ["## 现货行情对比", "", "时间为北京时间，价格和成交额均以 USDT 计。", "",
           "| 币种 | 最新价 | 今日 | 24 小时 | 今日开盘 | 今日最低 – 最高 | 24 小时成交额 | 报价时间 |",
           "|---|---:|---:|---:|---:|---:|---:|---|"]
    for q in quotes:
        out.append(f"| {q.code} | {price(q.last)} | {percent(q.today)} | {percent(q.rolling)} | "
                   f"{price(q.opening)} | {price(q.low)} – {price(q.high)} | {amount(q.turnover, q.source)} "
                   f"| {q.moment:%Y-%m-%d %H:%M:%S} |")
    out.append("")
    out.extend(f"- {q.code} · {links(q)}" for q in quotes)
    return "\n".join(out)


def main(args):
    diagnose = args[:1] == ["--check"]
    if diagnose:
        args = args[1:] or ["BTC"]
        print("行情接口诊断 v1.1.0（在技能实际运行环境发起请求）")
    if not 1 <= len(args) <= 5:
        print("请提供 1 至 5 个币种，例如 BTC ETH SOL。")
        return 2
    quotes, errors, seen = [], [], set()
    for i, raw in enumerate(args, 1):
        try:
            code = symbol(raw)
        except ValueError as exc:
            errors.append(f"第 {i} 项输入无效。{exc}")
            continue
        if code in seen:
            continue
        seen.add(code)
        try:
            if diagnose:
                print(f"\n**{code}/USDT**")
            quotes.append(query(code, diagnose))
        except Incomplete as exc:
            tick = exc.usable
            if tick:
                stamp = datetime.fromtimestamp(tick.ts / 1000, BJ)
                change = percent((tick.last / tick.prior - 1) * 100)
                errors.append(f"**{code}/USDT 简版行情** · {stamp:%Y-%m-%d %H:%M:%S} 北京时间\n\n"
                              f"[{tick.source} 现货]({tick.ticker_url}) **{price(tick.last)} USDT**"
                              f" · 24 小时涨跌 {change}。日内数据未通过核验，省略日内指标和参考位。")
            else:
                errors.append(f"**{code}/USDT 暂无可核验的现货行情。**")
            if not diagnose:
                errors.append(str(exc))
    if quotes and not diagnose:
        print(single(quotes[0]) if len(quotes) == 1 else comparison(quotes))
        print("\n*今日从北京时间零点起算。成交额仅代表对应平台。行情随时变化，不构成投资建议。*")
    for error in errors:
        print("\n" + error)
    return int(bool(errors))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
