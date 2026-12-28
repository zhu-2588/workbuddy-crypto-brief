# 数字货币行情简报 · WorkBuddy

**[下载完整项目 ZIP · v1.2.2](https://github.com/zhu-2588/workbuddy-crypto-brief/raw/refs/heads/main/dist/crypto-brief-1.2.2-full.zip)**　[下载 WorkBuddy 安装包](https://github.com/zhu-2588/workbuddy-crypto-brief/raw/refs/heads/main/dist/crypto-brief-1.2.2.zip)　[查看 SKILL.md](SKILL.md)

问「比特币今天的行情」，再发一句「SOL」，即可沿用同样格式查看另一个币种。问「对比 BTC、ETH 和 SOL」可得到同一张对比表，每行保留自己的报价时间和来源。

单币简报先列价格、今日与过去 24 小时的涨跌幅、日内开高低和成交额，再说明价格在日内区间的位置，列出短线参考位及计算依据。仅用于数据观察，不提供交易执行、账户连接、收益承诺或个性化投资建议。

## 从 GitHub 下载

完整项目包包含全部 7 个源文件。解压后就能看到技能定义、行情脚本、说明、构建工具和测试。安装包只包含技能运行需要的前两个文件。两种 ZIP 都把 `SKILL.md` 放在压缩包根目录，行情功能相同。

```text
SKILL.md
scripts/brief.py
README.md
build.py
tests/test_brief.py
.gitattributes
.gitignore
```

使用 GitHub 的 **Code → Download ZIP** 也能获取整个仓库。GitHub 自动加一层 `workbuddy-crypto-brief-main/`，解压后进入该目录即可找到 `SKILL.md`。其中 `dist/` 存放历次打包结果，完整项目包已排除这些重复的压缩文件。

## 在 WorkBuddy 更新 Skill

1. 如果提示“必须包含 SKILL.md 文件”，先点击“重新上传（清空）”。
2. 上传页支持 ZIP 时，直接选择顶部下载的 `crypto-brief-1.2.2.zip`。已下载整个仓库时，可在 `dist/` 中找到同一个文件。
3. 上传页要求选目录时，选择直接包含 `SKILL.md` 和 `scripts/` 的文件夹。检查文件树，确保 `SKILL.md` 在第一层。

## 本地试用

1. 在 WorkBuddy 打开「专家·技能·连接器 → 技能 → 添加技能 → 上传技能」，选择安装包，安装后在「已安装」中检查。详见[官方导入说明](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)。
2. 确保运行环境有 Python 3.9 或更高版本，允许执行技能脚本，且可依法访问公开数据源。无需额外 Python 包、API 密钥或交易账户。

也可在项目根目录运行以下命令。macOS 或 Linux 可把 python 换成 python3。

```bash
python -X utf8 scripts/brief.py SOL
python -X utf8 scripts/brief.py BTC ETH SOL
python -X utf8 scripts/brief.py --check BTC
```

## 中国大陆网络抽测

2026 年 12 月 28 日 10:44（北京时间），通过 Globalping 在中国大陆的中国电信 AS4134、中国联通 AS4837、中国移动 AS9808 各抽取一个节点，分别请求下表各项。每个请求所用城市可能不同。18 次 HTTPS 请求全部返回 HTTP 200，核对了交易对、报价时间和北京时间日线日期。单次耗时约 0.29 至 5.53 秒。

| 交易对 | 24 小时报价 | 北京时间日线 |
|---|---|---|
| BTC/USDT | [3/3 通过](https://api.globalping.io/v1/measurements/2zBIhidYbQm0nBxsT00021lXo) | [3/3 通过](https://api.globalping.io/v1/measurements/2OCH13vSJu6Ka0ara00021lXo) |
| ETH/USDT | [3/3 通过](https://api.globalping.io/v1/measurements/2dzVwheeR1ZrL0mUJ00021lXo) | [3/3 通过](https://api.globalping.io/v1/measurements/2Lfj5bji7x6aRHDSU00021lXo) |
| SOL/USDT | [3/3 通过](https://api.globalping.io/v1/measurements/2kqzXlDQw9EMBndos00021lXo) | [3/3 通过](https://api.globalping.io/v1/measurements/2XKGq749ziAGj2IeC00021lXo) |

链接为第三方测试记录，可能过期。Globalping 只用于开发阶段验证，技能运行时直接请求行情接口。抽测结果只代表当时的样本，不保证所有网络、企业防火墙或 WorkBuddy 客户端都可用。数据由境外服务商提供，网络连通性不能替代市场准入与合规审核。

## 查不到行情时

在 WorkBuddy 里说「诊断 BTC 行情接口」。确认输出开头标有 v1.2.2。诊断显示实际请求域名和耗时，依次校验报价与北京时间日线。报价请求失败时停止。每次网络操作超时设为 9 秒，超时或连接重置时最多重试一次。服务拒绝或限流时不重试。

| 诊断结果 | 可以检查什么 |
|---|---|
| 脚本未执行 | 核对已启用的技能版本、Python 版本、脚本运行权限 |
| DNS 失败、超时或权限不足 | 确认运行环境允许联网和访问相关域名，单凭超时无法确定原因 |
| TLS 错误、时钟异常 | 核对系统时间和证书信任配置，保留 HTTPS 校验 |
| HTTP 403、451 或 429 | 遵守服务的访问限制，限流时稍后重试 |
| 未提供交易对 | 该来源没有对应 USDT 现货数据，不能用美元报价替代 |

若日线请求失败，脚本会尽可能保留有效的最新价和 24 小时变化。全部失败时不会显示缓存或虚构价格。退出码 0 表示每个币种至少有一份完整行情，1 表示有缺失，2 表示参数数量错误。

## 数据与计算

| 项目 | 口径 |
|---|---|
| 今日涨跌 | 最新价相对北京时间当日零点起日线开盘价的变化 |
| 24 小时涨跌 | 最新价相对平台滚动窗口开盘价的变化 |
| 今日高低 | 同平台 UTC+8 日线，和滚动 24 小时高低价分开 |
| 24 小时成交额 | 当前平台该现货交易对的计价币成交额，单位 USDT |
| 时间 | 报价时间转为北京时间，超出 3 分钟、跨日或超前 30 秒的报价不采用 |

v1.2.2 只使用 [Binance 官方只读行情 API](https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md)，域名为 `data-api.binance.vision`。报价调用 `/api/v3/ticker/24hr`，日线调用 `/api/v3/klines`，使用 `interval=1d&timeZone=8&limit=2`。新版移除了旧版的三个请求域名。单一来源不可用时不向其他服务商发送请求。报价与日线分次读取，可能有短暂时间差。币种未上市、数据不一致、地区限制、限流、网络或本机时钟异常都可能导致查询失败。每次查询最多五个币种，失败项单独提示。

设昨日最高、最低和收盘价为 H、L 和 C。经典枢轴点 P = (H + L + C) / 3。R1 = 2P − L，S1 = 2P − H，R2 = P + (H − L)，S2 = P − (H − L)。候选位还包括今日开盘价、最高价和最低价。按现价上下分组，每侧取最近的两个不重复价位，数据不足时少列。S1 等标签说明计算公式，若现价跌到 S1 下方，S1 会显示为上方压力参考。价位只描述相对位置，无法保证价格反转或突破。

## 上架前核对清单

**发行状态**　此仓库提供独立开发的源码与本地测试包，未获 WorkBuddy 官方认证或市场审核。国内公开分发前，请先确认平台准入、数据授权和适用的监管要求。[银发〔2026〕42 号](https://www.shanghai.gov.cn/rzfwgj/20260320/ca5d3b3b19504111a379d730560f4274.html)涉及为虚拟货币交易提供信息中介和定价服务等限制。行情展示与技术分析存在合规风险，风险提示不能替代合规审查。

| 提审项目 | 可供核对的内容 |
|---|---|
| 名称与版本 | 数字货币行情简报 · 1.2.2 |
| 简介 | 输入币种，查看带时间和来源的 USDT 现货简报。分别展示北京时间今日涨跌和滚动 24 小时变化，支持最多五个币种对比。 |
| 作者 | 当前为 GitHub 用户名 zhu-2588，提交前请核实与实际入驻主体一致。修改后需重新打包。 |
| 运行条件 | Python 3.9+、技能脚本执行权限、HTTPS 出站访问。技能本身不收取费用。 |
| 数据与权限 | 脚本仅向 data-api.binance.vision 发送交易对、日线周期等查询参数，服务方可见网络请求信息。脚本不上传原始对话、不读取钱包或账户、不写入用户文件。 |
| 测试方法 | 先问「比特币今天的行情」，追问「SOL」核对换币取数，再问「比较 BTC 和 ETH」。断网时应提示无法核验，不生成报价。 |

参考[技能包结构](https://open.workbuddy.cn/docs/skill)、[开发者公约](https://open.workbuddy.cn/docs/developer-agreement)和[入驻与审核流程](https://open.workbuddy.cn/docs/what-is-open-platform)。客户端导入仅供本地使用。公开上架需要在开放平台另行完成资质认证、提交审核和发布。

## 开发与验证

```bash
python -m unittest discover -s tests -v
python -m pip install PyYAML
python build.py
```

单元测试使用模拟数据，可离线执行。仅构建脚本依赖 PyYAML。它检查 WorkBuddy 必填元数据、中英文示例、脚本版本及目录结构，生成并回读校验 `dist/crypto-brief-1.2.2-full.zip` 和 `dist/crypto-brief-1.2.2.zip`。从完整项目包解压后可运行以上命令重建两个包。
