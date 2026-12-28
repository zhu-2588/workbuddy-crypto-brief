"""Read-only USDT spot market snapshots. Python 3.9+, standard library only."""
import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

BJ = timezone(timedelta(hours=8))
DAY = 86_400_000
ALIASES = {"比特币": "BTC", "以太坊": "ETH", "索拉纳": "SOL", "狗狗币": "DOGE",
           "BITCOIN": "BTC", "ETHEREUM": "ETH", "SOLANA": "SOL", "DOGECOIN": "DOGE"}
NAMES = {"BTC": "比特币（BTC）", "ETH": "以太坊（ETH）", "SOL": "SOL（Solana）",
         "DOGE": "狗狗币（DOGE）"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_json(url):
    req = Request(url, headers={"User-Agent": "WorkBuddy-Crypto-Brief/1.0",
                                "Accept": "application/json"})
    with build_opener(NoRedirect()).open(req, timeout=5) as response:
        return json.loads(response.read(65536))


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
        raise ValueError("数值格式异常")
    n = Decimal(str(raw))
    if not zero and not n:
        raise ValueError("缺少有效价格")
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


def snapshot(code, source):
    if source == "OKX":
        pair = code + "-USDT"
        base = "https://www.okx.com/api/v5/market/"
        ticker_url = base + "ticker?instId=" + pair
        bars_url = base + "candles?instId=" + pair + "&bar=1D&limit=2"
        result = read_json(ticker_url)
        if result["code"] != "0":
            raise ValueError("无有效报价")
        t = result["data"][0]
        if t["instType"] != "SPOT" or t["instId"] != pair:
            raise ValueError("交易对不匹配")
        ts, last = int(t["ts"]), number(t["last"])
        prior, turnover = number(t["open24h"]), number(t["volCcy24h"], True)
        result = read_json(bars_url)
        if result["code"] != "0":
            raise ValueError("无日线")
        bars = result["data"]
    else:
        pair = code + "USDT"
        base = "https://api.binance.com/api/v3/"
        ticker_url = base + "ticker/24hr?symbol=" + pair
        bars_url = base + "klines?symbol=" + pair + "&interval=1d&timeZone=8&limit=2"
        t = read_json(ticker_url)
        if t["symbol"] != pair:
            raise ValueError("交易对不匹配")
        ts, last = int(t["closeTime"]), number(t["lastPrice"])
        prior, turnover = number(t["openPrice"]), number(t["quoteVolume"], True)
        bars = read_json(bars_url)

    now = int(time.time() * 1000)
    offset = 8 * 3_600_000
    midnight = (ts + offset) // DAY * DAY - offset
    if not -30000 <= now - ts <= 180000 or not midnight <= now < midnight + DAY:
        raise ValueError("报价过期或时钟异常")
    rows = {int(row[0]): row for row in bars}
    current = rows[midnight]
    opening, high, low, close = map(number, current[1:5])
    if not low <= min(opening, close, last) <= max(opening, close, last) <= high:
        raise ValueError("行情与日线不一致")
    yesterday = ()
    if midnight - DAY in rows:
        prev = rows[midnight - DAY]
        h, l, c = map(number, prev[2:5])
        if l <= c <= h and (source != "OKX" or prev[8] == "1"):
            yesterday = (h, l, c)
    return Snapshot(code, source, datetime.fromtimestamp(ts / 1000, BJ), last,
                    opening, high, low, prior, turnover, yesterday, ticker_url, bars_url)


def query(code):
    reasons = []
    for source in ("OKX", "Binance"):
        try:
            return snapshot(code, source)
        except HTTPError as exc:
            reason = f"HTTP {exc.code}"
        except (OSError, HTTPException):
            reason = "网络或接口不可用"
        except (KeyError, IndexError, TypeError, ValueError, InvalidOperation, OverflowError):
            reason = "交易对不可用、数据过期或不一致"
        reasons.append(f"{source} {reason}")
    raise ValueError("，".join(reasons))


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


def amount(n):
    for unit, suffix in ((100000000, " 亿"), (10000, " 万"), (1, "")):
        if n >= unit or unit == 1:
            return f"{n / unit:,.2f}{suffix} USDT"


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
           f"| 24 小时成交额（{q.source}） | {amount(q.turnover)} |", "", "### 短线走势", ""]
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
                   f"{price(q.opening)} | {price(q.low)} – {price(q.high)} | {amount(q.turnover)} "
                   f"| {q.moment:%Y-%m-%d %H:%M:%S} |")
    out.append("")
    out.extend(f"- {q.code} · {links(q)}" for q in quotes)
    return "\n".join(out)


def main(args):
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
            quotes.append(query(code))
        except ValueError as exc:
            errors.append(f"{code}/USDT 暂无可核验的现货行情（{exc}）。")
    if quotes:
        print(single(quotes[0]) if len(quotes) == 1 else comparison(quotes))
        print("\n*今日从北京时间零点起算。成交额仅代表对应平台。行情随时变化，不构成投资建议。*")
    for error in errors:
        print("\n" + error)
    return int(bool(errors))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
