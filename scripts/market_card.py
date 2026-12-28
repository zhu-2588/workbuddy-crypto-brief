"""Self-contained market chart. All text, CSS and geometry are produced locally."""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
from html import escape
from pathlib import Path
from tempfile import mkdtemp

INK, MUTED, RULE = "#191e25", "#59616a", "#e5e8ec"
GREEN, RED = "#538913", "#cf393b"
FONT = "Segoe UI, Arial, Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif"


def color(n):
    return RED if n > 0 else GREEN if n < 0 else MUTED


def pct(n):
    n = n.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{n:+.2f}%" if n else "0.00%"


def axis(values):
    bottom, top = min(values), max(values)
    span = top - bottom or top * Decimal("0.006")
    unit = Decimal(10) ** (span / 5).adjusted()
    step = next(unit * n for n in (1, 2, Decimal("2.5"), 5, 10) if unit * n >= span / 6)
    lo = max(Decimal(0), ((bottom - span / 12) / step).to_integral_value(rounding=ROUND_FLOOR) * step)
    hi = ((top + span / 12) / step).to_integral_value(rounding=ROUND_CEILING) * step
    return [lo + step * i for i in range(int((hi - lo) / step) + 1)]


def draw(q, candles, price):
    # The x-axis gives the beginning of each hourly bucket, including the live one.
    change = color(q.today)
    nodes = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="454" viewBox="0 0 960 454" '
        f'role="img" aria-label="{q.code} / USDT 今日行情" font-family="{FONT}">',
        f'<title>{q.code}/USDT · {q.moment:%Y-%m-%d %H:%M:%S} 北京时间</title>',
        '<rect x="1" y="1" width="958" height="452" rx="18" fill="white" stroke="#dfe3e7"/>',
        '<style>.pt:hover circle{r:6px} .tip{opacity:0;pointer-events:none}.pt:hover .tip{opacity:1}</style>'
    ]
    add = nodes.append

    def label(x, y, text, size=14, fill=INK, weight=400, anchor="start"):
        add(f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" fill="{fill}" '
            f'font-size="{size}" font-weight="{weight}">{escape(str(text))}</text>')

    pair = q.code + " / USDT"
    txt = price(q.last)
    pair_size = min(18, 270 / len(pair))
    price_x = 28 + len(pair) * pair_size * .63
    price_size = min(29, 390 / len(txt))
    label(22, 45, pair, pair_size, INK, 600)
    label(price_x, 46, txt, price_size, INK, 600)
    label(price_x + len(txt) * price_size * .53 + 14, 45, pct(q.today) + " 今日", 16, change, 600)
    label(938, 44, f"{q.moment:%m月%d日 %H:%M} 北京时间 · {q.source}", 14, MUTED, anchor="end")

    for i, (name, val) in enumerate([("今日开盘", price(q.opening)), ("今日最高", price(q.high)),
                                      ("今日最低", price(q.low)), ("24h 涨跌", pct(q.rolling))]):
        x = 22 + i * 232
        add(f'<rect x="{x}" y="68" rx="10" width="220" height="76" fill="#f6f7f8"/>')
        label(x+15, 95, name, 14, MUTED)
        label(x+15, 126, val, min(22, 305 / len(val)), color(q.rolling) if i == 3 else INK, 500)

    add(f'<rect x="22" y="168" width="11" height="11" rx="3" fill="{change}"/>')
    label(42, 179, "今日逐小时收盘价（USDT）", 14, MUTED)
    label(938, 179, "横轴为每小时起点 · 末点为现价", 13, MUTED, anchor="end")
    values = [c[3] for c in candles]
    ticks = axis(values)
    decimals = max(0, -(ticks[1] - ticks[0]).normalize().as_tuple().exponent)
    labels = [f"{v:,.{decimals}f}" for v in ticks]
    left, right, top, bottom = max(78, 32 + 8 * max(map(len, labels))), 923, 205, 408
    y = lambda v: bottom - float((v - ticks[0]) / (ticks[-1] - ticks[0])) * (bottom - top)
    for v, name in zip(ticks, labels):
        add(f'<path d="M {left} {y(v):.2f} H {right}" stroke="{RULE}" fill="none"/>')
        label(left-12, y(v)+4, name, 12.5, MUTED, anchor="end")

    dx = (right-left) / max(1, len(values)-1)
    xy = [(left+dx*i, y(v)) for i, v in enumerate(values)]
    if len(values) == 1:
        xy = [((left+right)/2, y(values[0]))]
        label(480, 242, "首个小时尚未结束", 14, MUTED, anchor="middle")
    points = " ".join(f"{x:.2f},{py:.2f}" for x, py in xy)
    add(f'<polyline points="{points}" fill="none" stroke="{change}" stroke-width="2.3" '
        'stroke-linecap="round" stroke-linejoin="round"/>')
    for i, (x, py) in enumerate(xy):
        live = i == len(values)-1
        if live or len(xy) <= 14 or (i % 2 == 0 and i < len(xy)-2):
            label(x, 433, f"{i:02d}:00", 12.5, MUTED, anchor="middle")
        if live:
            add(f'<circle cx="{x}" cy="{py}" r="9" fill="{change}" opacity=".14"/>')
        add(f'<circle cx="{x}" cy="{py}" r="{4.8 if live else 3.6}" fill="{change}"/>')
    # Hit areas do not depend on the line thickness. No external JS or fonts.
    for i, (x, py) in enumerate(xy):
        live = i == len(values)-1
        desc = (f"{q.moment:%H:%M} 现价" if live else f"{i:02d} 时收盘") + "  " + price(values[i])
        width = max(164, len(desc)*9+24)
        tx, ty = min(max(x-width/2, left), 940-width), py-48 if py > 254 else py+16
        add(f'<g class="pt"><rect x="{max(left-12, x-dx/2)}" y="{top-6}" '
            f'width="{min(right+12,x+dx/2)-max(left-12,x-dx/2)}" height="{bottom-top+12}" fill="transparent"/>')
        add(f'<g class="tip"><rect x="{tx}" y="{ty}" width="{width}" height="33" rx="6" fill="{INK}"/>')
        label(tx+width/2, ty+22, desc, 14, "white", 500, "middle")
        add('</g></g>')
    add('</svg>')
    return "".join(nodes)


def commentary(q, candles, price, levels):
    notes = []
    hi = next((i for i, c in enumerate(candles) if c[1] == q.high), None)
    lo = next((i for i, c in enumerate(candles) if c[2] == q.low), None)
    if hi is not None and lo is not None and hi != lo:
        first, second = sorted((hi, lo))
        a, b = ("高", "低") if hi < lo else ("低", "高")
        notes.append(f"日内{a}点出现在 {first:02d}:00 这一小时，{b}点出现在 {second:02d}:00 这一小时。")
    if q.high != q.low:
        position = (q.last - q.low) / (q.high - q.low)
        if position < Decimal("0.33"):
            notes.append(f"现价靠近日内低点，较最高价回落 {(1-q.last/q.high)*100:.2f}%。")
        elif position > Decimal("0.67"):
            notes.append(f"现价靠近日内高点，较最低价回升 {(q.last/q.low-1)*100:.2f}%。")
        else:
            notes.append("现价位于今日高低区间的中部。")
    else:
        notes.append("目前日内最高价与最低价相同。")
    refs = [f"{kind}参考 {price(items[0][0])}（{items[0][1]}）" for kind, items in reversed(levels) if items]
    if refs:
        notes.append("，".join(refs) + "。")
    return "".join(notes)


def report(q, candles, ratio, hourly_url, price, amount, levels):
    chart = draw(q, candles, price)
    title = f"{q.code} 今日行情 · {q.moment:%Y-%m-%d %H:%M} 北京时间"
    fields = [
        ("现价", f"{price(q.last)} USDT（{q.source} 现货）"),
        ("今日表现", f"开盘 {price(q.opening)}，最高 {price(q.high)}，最低 {price(q.low)}，日内 {pct(q.today)}"),
    ]
    interval = "，区间 " + " – ".join(map(price, q.rolling_range)) if q.rolling_range else ""
    fields.append(("近 24 小时", f"{pct(q.rolling)}{interval}，成交额 {amount(q.turnover)}"))
    if q.history:
        fields.append(("中期表现", "，".join(f"较 {days} 天前收盘 {pct(delta)}" for days, delta in q.history)))
    if ratio is not None:
        fields.append((q.code + "/BTC", format(ratio.normalize(), "f")))
    note = commentary(q, candles, price, levels)
    sources = [("现货报价", q.ticker_url), ("日线", q.bars_url), ("小时线", hourly_url)]
    if ratio is not None:
        sources.append((q.code + "/BTC", q.ticker_url[:-4]+"BTC"))
    items = "".join(f"<li><b>{escape(k)}</b>　{escape(v)}</li>" for k,v in fields)
    links = " · ".join(f'<a href="{escape(url)}">{name}</a>' for name,url in sources)
    page = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
*{{box-sizing:border-box}}body{{margin:24px auto;max-width:1000px;padding:0 20px;color:{INK};
font:16px/1.85 {FONT};font-variant-numeric:tabular-nums}}svg{{display:block;width:100%;height:auto}}
h1{{font-size:18px;margin:22px 0 4px}}ul{{padding-left:21px;margin:4px 0}}p{{margin:12px 0}}
footer{{border-top:1px solid {RULE};padding:12px 0;color:{MUTED};font-size:13px}}a{{color:#315989}}
@media(max-width:620px){{body{{padding:0 12px;font-size:15px}}section{{overflow-x:auto}}svg{{min-width:720px}}}}
</style><section>{chart}</section><h1>{title}</h1><ul>{items}</ul>
<p><b>盘面解读</b>　{escape(note)}</p><footer>{links}<br>价格以 USDT 计。参考位依据今日价格和昨日枢轴点计算，仅供观察。</footer></html>"""
    folder = Path(mkdtemp(prefix=f"market-{q.code}-{q.moment:%Y%m%d-%H%M%S}-", dir=".")).resolve()
    image, html = folder / "card.svg", folder / "report.html"
    image.write_text(chart, encoding="utf-8")
    html.write_text(page, encoding="utf-8")
    out = [f"![{q.code} 今日行情图](<{image.as_posix()}>)", "", f"**{title}**", ""]
    out.extend(f"- **{k}**　{v}" for k, v in fields)
    out.extend(["", f"**盘面解读**　{note}", "", f"[打开交互图表](<{html.as_posix()}>) · "
                + " · ".join(f"[{name}]({url})" for name,url in sources)])
    return "\n".join(out)
