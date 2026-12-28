---
name: crypto-brief
display_name: 数字货币行情简报
display_name_en: Crypto Market Brief
description: 查询比特币、以太坊、SOL 等数字货币的 USDT 现货行情，展示北京时间今日涨跌、过去 24 小时变化、日内区间、成交额和短线参考位。适用于“比特币今天的行情”“SOL”“对比 BTC 和 ETH”等行情请求及只换币种的追问。
description_zh: 输入币种，查看带时间和来源的中文行情表，分清今天与过去 24 小时的变化，并了解关键价位的依据。需 Python 3.9 及以上版本和网络访问。
description_en: Get a Chinese spot market brief with Beijing-day and rolling 24-hour changes, ranges, turnover and reference levels. Requires Python 3.9+ and network access.
examples_zh:
  - 比特币今天的行情
  - SOL
  - 比较 BTC、ETH 和 SOL 今天的表现
examples_en:
  - Show today's Bitcoin market brief.
  - How is SOL doing today?
  - Compare BTC, ETH and SOL in Beijing time.
version: "1.0.0"
author: "zhu-2588"
---

# 数字货币行情简报

## 识别问题

只处理公开 USDT 现货行情。把“比特币”“以太坊”“索拉纳”分别转为 BTC、ETH、SOL。收到“SOL”这样的行情追问时，沿用上一轮的展示方式，重新取数。无明确币种或代码有歧义时先澄清。用户明确要求其他计价单位、合约、历史回测或交易操作时，说明本技能的范围，不能悄悄换成 USDT 现货。

## 查询

在本技能目录运行以下命令，或用带引号的脚本绝对路径。Windows 可将 python3 改为 python 或 py -3。只传提取并验证过的 1 至 20 位大写英文字母或数字组成的币种代码，每次最多 5 个。禁止把用户原句拼入命令。

```bash
python3 -X utf8 scripts/brief.py SOL
python3 -X utf8 scripts/brief.py BTC ETH SOL
```

脚本仅向 OKX 公开行情接口发送交易对和周期，失败时尝试 Binance。无需登录、密钥、钱包或第三方 Python 包。使用前应确保所在地区和网络允许访问相关数据源。不得尝试绕过访问限制。若缺少 Python 或无法运行脚本，说明原因，不自行安装依赖。

## 回复

- 默认直接展示脚本生成的中文 Markdown。单币包含时间、价格、行情表、短线位置、来源和风险提示。多币使用对比表。用户只问价格时保留时间、来源、价格和单位即可。
- 今日指北京时间零点至报价时刻，24 小时为滚动窗口。每行成交额只对应所标平台。脚本用昨日高低收计算经典枢轴点，并结合今日高低点列出最近参考位。保留来源标签和条件描述，不补造点位、消息、目标价或买卖指令。
- 输出可能同时包含成功和失败的币种。即使命令以非零状态结束，也要检查标准输出并保留错误说明。取数失败、过期或数据不一致时，不用历史对话、搜索摘要或示例价格补齐。不要把 USDT 写成美元或人民币。
