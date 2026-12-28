---
name: crypto-brief
display_name: 数字货币行情简报
display_name_en: Crypto Market Brief
description: 查询比特币、以太坊、SOL 等数字货币的 USDT 现货行情，展示北京时间今日涨跌、过去 24 小时变化、日内区间、成交额和短线参考位。适用于“比特币今天的行情”“SOL”“对比 BTC 和 ETH”“诊断 BTC 行情接口”等请求及只换币种的追问。
description_zh: 输入币种，查看报价卡片、逐小时走势图和盘面解读，或对比多个币种。需 Python 3.9 及以上版本、网络和图表输出目录的写入权限。
description_en: Get a Chinese spot market brief with Beijing-day and rolling 24-hour changes, ranges, turnover and reference levels. Requires Python 3.9+ and network access.
examples_zh:
  - 比特币今天的行情
  - SOL
  - 比较 BTC、ETH 和 SOL 今天的表现
examples_en:
  - Show today's Bitcoin market brief.
  - How is SOL doing today?
  - Compare BTC, ETH and SOL in Beijing time.
version: "1.3.0"
author: "zhu-2588"
---

# 数字货币行情简报

## 识别问题

只处理公开 USDT 现货行情。把“比特币”“以太坊”“索拉纳”分别转为 BTC、ETH、SOL。收到“SOL”这样的行情追问时，沿用上一轮的展示方式，重新取数。无明确币种或代码有歧义时先澄清。用户明确要求其他计价单位、合约、历史回测或交易操作时，说明本技能的范围，不能悄悄换成 USDT 现货。

## 查询

单币行情默认使用第一条命令（带 --card）。在当前任务可写的输出目录运行，使用随本技能提供的 scripts/brief.py 的带引号绝对路径。下方路径以技能目录为基准，scripts/market_card.py 须与 brief.py 同目录。Windows 可将 python3 改为 python 或 py -3。多币对比、用户只问价格或明确只要文字时省略 --card。只传提取并验证过的 1 至 20 位大写英文字母或数字组成的币种代码，每次最多 5 个。禁止把用户原句拼入命令。

```bash
python3 -B -X utf8 scripts/brief.py --card ETH
python3 -B -X utf8 scripts/brief.py SOL
python3 -X utf8 scripts/brief.py BTC ETH SOL
```

仅访问 Binance 官方公开行情专用域名 `data-api.binance.vision` 的报价和日线接口。不要改用旧版接口、镜像或代理。只发送行情查询所需的交易对和周期等参数。无需登录、密钥、钱包或第三方 Python 包。使用前应确保所在地区和网络允许访问相关数据源。不得尝试绕过访问限制。若缺少 Python 或无法运行脚本，说明具体执行错误，不自行安装依赖，也不声称行情接口已失败。

## 诊断与缺失数据

用户说“诊断 BTC 行情接口”或反馈行情查不到时，在技能目录执行下列命令。可替换末尾币种。普通查询已经显示接口失败原因时不重复请求。

```bash
python3 -X utf8 scripts/brief.py --check BTC
```

诊断模式先验证 24 小时报价，再验证北京时间日线。报价失败就停止，不能声称日线也失败。按原样保留脚本版本、域名、耗时、失败步骤和原因，区分 DNS、超时、TLS、HTTP 状态码、交易对缺失和时钟异常。不要仅凭超时判断为地区限制。若未执行成功，如实报告环境问题。不要展示密钥、用户目录、代理配置或原始错误堆栈。

只拿到有效报价时，保留带时间和来源的简版行情，不补造日线。如果用户提供了行情截图或表格，可以仅按所给材料说明可读的价格、时间和单位，标注“用户提供的历史快照，未经实时核验”。不索取账户资料。

## 回复

- 单币按“行情图 → 简报 → 盘面解读”展示。先用客户端支持的本地图片预览展示命令返回的 card.svg，保留 Markdown 图片引用及 report.html 的可点击链接。图片无法内嵌时，先展示可打开的 HTML 报告，再给简报。不要发送 SVG 源码、HTML 源码或只给路径。图表文件仅在任务输出目录的独立子目录中生成，不要把产物打回技能包。
- 卡片顶部是币种、现价、今日涨跌和时间，四个指标依次为今日开盘、最高、最低、24 小时涨跌。红涨绿跌。横轴按北京时间的小时起点标记，最后一点为未收盘的最新价。缺少小时线时直接保留脚本返回的文字行情和原因，不绘制虚构曲线。
- 图下保留脚本生成的今日、24 小时、7 天与 30 天前收盘对比、可用的 BTC 比价、盘面解读与来源。只标实际使用的 Binance，禁止声称第二来源交叉验证。多币使用对比表。用户只问价格时保留时间、来源、价格和单位即可。
- 今日指北京时间零点至报价时刻，24 小时为滚动窗口。每行成交额只对应所标平台。脚本用昨日高低收计算经典枢轴点，并结合今日高低点列出最近参考位。保留来源标签和条件描述，不补造点位、消息、目标价或买卖指令。
- 输出可能同时包含成功和失败的币种。即使命令以非零状态结束，也要检查标准输出并保留错误说明。取数失败、过期或数据不一致时，不用历史对话、搜索摘要或示例价格补齐。不要把 USDT 写成美元或人民币。
