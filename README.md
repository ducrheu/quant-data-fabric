# Quant Data Fabric

面向量化研究的 Point-in-Time（PIT）金融数据平台。

## 为什么需要 PIT

回测只能使用"当时真实可获得"的信息。每条金融事实都带有三个不同的时间：

| 字段 | 含义 |
|---|---|
| `event_time` | 这条数据描述的报告期（如 2025 年报） |
| `available_time` | 市场第一次知道它的时间（如公告日） |
| `as_of_time` | 你查询时站在哪一天 |

用 `available_time <= as_of_time` 过滤，就能避免未来函数（look-ahead bias）。

举个例子：2025 年报的 `event_time` 是 2025-12-31，但 `available_time` 是 2026-04-30。
在 2026-03-01 做回测时，这条数据必须不可见。

## 架构

```
数据源（Tushare / Baostock）
      │
      ▼
Connector           拉取原始数据，包装成 RawRecord
      │
      ▼
Validator（格式）    拦截字段缺失、格式错误的数据
      │
      ▼
Normalizer          把数据源字段映射为统一领域模型
      │
      ▼
Validator（业务）    拦截数值不合理的记录
      │
      ▼
Repository          写入 DuckDB，保证幂等
      │
      ▼
Pipeline            编排整条链路，输出处理结果
```

分层原则：

- **格式校验跟随数据源**：不同数据源的字段格式不同，各自校验。
- **业务校验跟随统一模型**：规范化之后的记录结构一致，规则可以全域复用。
- **Connector 返回原始数据而非领域模型**：保留原始证据，便于回溯与重新规范化。
- **血缘由编排层建立**：批次边界只有 Pipeline 知道（它调一次 Connector），而读库
  权力在 Repository；因此 `batch_id` 由 Pipeline 生成、由 Repository 写入。

因子域**不在这条链上**：`factor_daily` 由本地数据派生（行情动量由 `scripts/research/run_factor.py` 派生，财报因子由 `src/pipelines/financial_factor.py` 派生），
写入独立的 DuckDB。上面这条链只负责把外部数据搬进来，因子是链下游的派生计算。

## 项目速览

| 指标 | 结果 |
|---|---|
| 行情数据 | 124,045 行（300 只 × 417 个交易日） |
| 财务数据 | 2,393 行（300 只 × 8 季，2023Q1–2024Q4） |
| 覆盖交易日 | 417 个交易日（2025-01-02 ~ 2026-09-18） |
| 离线测试 | 155 个用例（38 个测试文件，无需网络） |
| 可复现 demo | 2 个：`demo.py` 全链路假数据；`demo_replay.py` 真实库回放 |
| 因子评价 | `mom_20d` 三种口径；Spearman rank IC、分位组合、多空价差、多窗口敏感性与流动性中性化 |
| 摄入对账 | `ingest_log` 按日记录，支持断点恢复与“日志 vs 实际表”对账 |

30 秒验证：

```bash
python demo.py          # 假数据走完整链路，打印 PIT 四条保证 + 血缘
python demo_replay.py   # 只读打开本地 DuckDB：行情规模 + 摄入对账 + 财务域 PIT
pytest -q               # 运行离线测试套件（38 个文件）
```

## 数据域

| 数据域 | 数据源接口 | 领域模型 | 数据表 |
|---|---|---|---|
| 财务 | Baostock `query_profit_data` / `query_dupont_data`（Tushare `income` 本账号无权限） | `FinancialRecord` | `financial_fact` |
| 行情 | Tushare `daily`（按交易日全市场批量） | `PriceRecord` | `price_daily` |
| 每日指标 | Tushare `daily_basic` / Baostock 日线估值字段 | `DailyBasicRecord` | `daily_basic` |
| 因子 | 由 `price_daily` / `financial_fact` 本地派生 | `FactorRecord` | `factor_daily` |

因子不是外部数据源，而是行情数据的派生结果：
`mom_20d = close_t / close_{t-20} − 1`，只使用截至 `t` 的收盘价，因此不存在未来函数。

参考数据以快照文件的形式提交进 Git，保证可复现、带出处：

| 快照 | 内容 | 出处 |
|---|---|---|
| `data/universe.json` | 300 只股票池（`as_of` = 20250102，`seed` = 20250102，候选 5106 只） | Tushare `daily` |
| `data/trading_days.json` | 417 个交易日（2025-01-02 ~ 2026-09-18） | 上证指数日线 |

股票池必须从"当时真实存在的全市场"里抽样，不能拿今天的成分股回到过去回测：
否则已经退市、被剔除的股票会从样本里消失，收益被系统性高估（幸存者偏差）。
除数据域之外还有三张**元数据表**：`ingest_log`（行情按日摄入账本，用于断点恢复）、
`ingest_batch`（每次 API 调用的血缘记录）与 `financial_ingest_log`（财务季频按
`(source, code, year, quarter)` 记账，用于断点恢复）。它们只记录"过程"，不参与研究口径。

## 核心设计

- **幂等**：重复摄入不会产生重复行。财务事实用「先查后写」判重（`(available_time,
  value)` 全同即判 `duplicate`），写入返回 `SaveOutcome`；行情与因子表用 `UNIQUE`
  约束 + `ON CONFLICT DO NOTHING`，写入返回实际插入行数。
- **Revision 生命周期**：财务事实的唯一键为 `(symbol, metric_name, source, event_time, revision_id)`，**来源也是事实身份的一部分**——同一报告期、同一指标、不同数据源各存各的，不会被误判为「重述」。
  同一报告期的多个版本**共存、不覆盖**。写入时仓储层先查该事实的已有版本：若
  `(available_time, value)` 完全一致则判为重复（幂等重跑），否则 `revision_id = max + 1`
  落为新版本。写入返回 `SaveOutcome`（`inserted` / `restated` / `duplicate`），流水线据此
  区分「新增」「重述」「重复跳过」。旧实现用 `ON CONFLICT DO NOTHING`，重述数据会被静默
  丢弃、且与幂等重跑同样计为 `skipped`——这是 V0.4 修掉的洞。
  PIT 查询按 `available_time` 取"当时可见的最新版本"，并列时以 `revision_id` 兜底排序。
- **PIT 查询**：以 `available_time <= as_of_time` 为闸门，支持两种模式——
  取全局最新可见值，或通过 `event_time` 精确查询指定报告期。
- **部分成功**：单条坏数据只跳过并记录，不影响整批入库，结果对象汇报
  `total / saved / skipped / failed` 与逐条错误原因。
- **依赖注入**：Connector 由外部注入数据客户端，因此全部测试可离线运行。
- **参考数据快照**：股票池用固定 seed 抽样，先排序再抽（结果与输入顺序无关），
  快照记录 `as_of` 与来源；交易日历取自指数日线（`trade_cal` 在本账号档位限频不可用）。
- **按日批量摄入 + 断点恢复**：`ingest_log` 以 `(trade_date, source)` 记录 `status` 与
  `market_rows / kept / saved / skipped`；重跑时跳过已成功的交易日，失败的下次重跑，
  收尾时对账"日志说成功的天"与"价格表里实际存在的天"。
- **因子评价可测试**：rank IC、分位组合、多空价差、重叠感知的 t 值都放在
  `src/factors/evaluate.py`，是纯函数、可单测；`scripts/research/run_analysis.py` 只负责打印。

## 设计取舍

- **为什么用 DuckDB**：单机研究场景、零部署、列式存储，适合分析型查询；
  当数据量或并发需求上升时再考虑迁移。
- **为什么不引入 ORM**：PIT 查询需要精确控制排序、过滤与冲突处理，显式 SQL 更可控。
- **为什么保留 RawRecord**：原始数据是审计与重放的基础，规范化只做映射不做丢弃。
- **为什么不把业务校验放在数据源层**：业务规则与数据源无关，放在统一模型层只需维护一份。
- **为什么用秩相关（Spearman）而不是 Pearson**：收益分布存在极端值，秩相关只关心
  排序，不受异常点量级影响。
- **为什么研究脚本可以"看未来"**：`forward_return` 只在因子评价阶段使用；
  `src/` 下的生产管道严禁使用未来信息——这条边界就是"怎么防未来函数"的答案。

## 使用示例

```python
from datetime import datetime
from src.repositories.financial import FinancialRepository

repo = FinancialRepository("data/quant_data.duckdb")

# 站在 2026-05-10：2025 年报（available_time = 2026-04-30）已可见
repo.get_pit("600519.SH", "net_income", "tushare", datetime(2026, 5, 10))
# -> 800 亿

# 站在披露前：同一份数据在 2026-03-01 还不存在
repo.get_pit("600519.SH", "net_income", "tushare", datetime(2026, 3, 1))
# -> None

# 精确查询指定报告期
repo.get_pit(
    "600519.SH",
    "net_income",
    "tushare",
    datetime(2026, 5, 10),
    event_time=datetime(2025, 12, 31),
)
```

上面两个查询就是 `demo.py` 第 [3] 段打印的内容，可离线复现。

重述（同一报告期的更正公告）会作为**新版本**落库，历史不被改写：`as_of = 2026-05-10`
查出仍是 800 亿，`as_of = 2026-07-01` 才是修正后的 780 亿。这两个查询是 `demo.py`
第 [3] / [4] 段的离线复现。按批次反查血缘见同文件第 [5] 段：
`IngestBatchRepository.get(batch_id)[3]` 返回该次调用的 `params`。

## 项目结构

```
src/
├── config.py                  配置与密钥加载（从 .env 读取）与各数据库路径
├── connectors/                数据接入层（Baostock 财务与估值 / Tushare 财务与行情 / CSV）
├── domain/                    领域模型层（RawRecord / FinancialRecord / PriceRecord / DailyBasicRecord / FactorRecord）
├── normalizers/               规范化层（源字段 → 统一模型）
├── validators/                校验层（格式校验 + 业务校验）
├── repositories/              存储层（财务 / 财务断点日志 / 行情 / 每日指标 / 因子 / 摄入日志 / 摄入批次）
├── factors/                   因子层（动量与财报因子计算 / 中性化 / 因子评价指标 / 回测引擎）
├── pipelines/                 编排层（行情 / 财务 / 动量因子 / 财报因子派生流水线）
├── trading_calendar.py        交易日历快照的读写
└── universe.py                股票池快照的读写与可复现抽样
scripts/
├── ingest/
│   ├── run_universe.py        构建参考数据快照（股票池 + 交易日历，需要网络与 token）
│   ├── run_ingest.py          按交易日摄入全市场行情（需要网络与 token，支持断点恢复）
│   ├── run_daily_basic.py     按交易日摄入 Tushare daily_basic（市值/换手/估值，支持断点恢复）
│   ├── run_daily_basic_backfill.py  用 Baostock 回填 daily_basic（换手/PE/PB，无需 token）
│   └── run_financial_backfill.py    用 Baostock 回填财务季频数据（需要网络，支持断点恢复）
└── research/
    ├── run_factor.py          从行情库计算 mom_20d 因子（本地）
    ├── run_analysis.py        因子评价研究脚本（IC / 分位组合 / 多空价差，本地）
    ├── run_backtest.py        非重叠回测（每 20 日调仓、次日开盘成交、含成本敏感性，本地）
    ├── run_sensitivity.py     动量窗口参数敏感性检验（H ∈ {10, 20, 40}，本地）
    └── run_neutralize.py      流动性（log amount）中性化对比检验（本地）
tests/                         单元测试与集成测试（38 个文件，155 个用例，无需网络）
data/
├── universe.json              股票池参考快照（300 只）
├── trading_days.json          交易日历快照（417 个交易日）
└── raw/financial.csv          CSV 连接器测试/示例数据
demo.py                        离线演示入口：假数据走完整链路，演示 PIT 四条保证 + 数据血缘（5 段）
demo_replay.py                 真实库回放：只读打开本地 DuckDB，打印规模与摄入对账
```

## 快速开始

需要 Python 3.11 及以上。

```bash
pip install -e ".[dev]"

# 在项目根目录创建 .env，写入你的 Tushare token（不要提交到 Git）
# TUSHARE_TOKEN=***

python demo.py                                  # 离线演示：假数据、零网络，演示 PIT 四条保证 + 数据血缘

python -m scripts.ingest.run_universe           # 重建股票池与交易日历快照（需要网络与 token）
python -m scripts.ingest.run_ingest 5           # 只摄入前 5 个交易日（试跑）；不带参数则摄入全部
python -m scripts.ingest.run_financial_backfill 5     # 用 Baostock 回填 5 个财务请求（试跑）
python -m scripts.ingest.run_daily_basic_backfill 10  # 用 Baostock 回填 10 只估值/换手（试跑）
python -m scripts.research.run_factor           # 由行情库计算 mom_20d

python demo_replay.py                           # 回放真实库：数据规模 + 摄入对账（需先建库）
python -m scripts.research.run_analysis         # 输出 IC、分位组合收益与多空价差（三种显著口径）
python -m scripts.research.run_backtest         # 非重叠回测：净值 / 年化 / Sharpe / 回撤 / 换手 + 成本敏感性
python -m scripts.research.run_sensitivity      # 动量窗口参数敏感性（H = 10 / 20 / 40）
python -m scripts.research.run_neutralize       # 流动性（log amount）中性化对比

python -m pytest                                # 运行全部测试，无需网络
```

注：`data/*.duckdb` 不进 Git，所以 `demo_replay.py` 需要先跑上面三条建库命令；
`demo.py` 不依赖任何数据，clone 下来就能跑。

## 测试

测试覆盖数据模型、连接器、校验器、规范化器、仓储层、PIT 查询、流水线编排、
股票池抽样、交易日历、因子计算与因子评价。

关键测试场景包括：

- 幂等性：重复写入不产生重复数据，并区分「新增」「重述」「重复跳过」三种结果。
- Revision：同一报告期的新披露落为**新版本**（`restated`），完全重复判为
  `duplicate`；重述不覆盖历史版本。
- 血缘：批次创建即写 `running`，收口后写入计数与 `finished_at`；摄入的事实行
  回指正确的 `batch_id`；有坏行时批次状态为 `partial`。
- PIT 正确性：未来数据不可见；同一报告期的多个版本按 `available_time` 返回
  "当时可见的最新版本"。
- 插入顺序无关：查询结果只由数据内容决定，不受写入顺序影响。
- 多报告期演进：不同报告期在同一查询时点返回正确版本。
- 边界情况：如 `high == low` 的平价交易日属于合法数据。
- 参考数据：股票池抽样与输入顺序无关、固定 seed 可复现；日历快照去重排序。
- 摄入日志：只把 `success` 的日子算作已完成；同一天重复记录按主键覆盖。
- 因子评价：秩相关对手算值、分位组合的分组与顺序、多空价差的符号与方向。
- 回测引擎：调仓周期首尾相接、不重叠；成交价严格晚于信号日；换手率、Sharpe 年化、
  最大回撤、成本扣减（含"换手 × 2"）各有断言。
- 多源财务：同一条流水线跑 Tushare 与 Baostock 两个源；同报告期、同指标、不同源**互不覆盖**。
- 财务断点：`empty` 也算完成（未上市/无该期报告不重试）；`failed` 不算完成（下次自动重试）；
  同一请求键覆盖而不重复。
- 符号映射：`sh.600519` ↔ `600519.SH` 双向映射互为逆函数（往返测试）。
- 测试隔离：每个测试使用独立临时数据库，不污染项目目录。

## 已知局限

- 财务域已接入真实数据：Baostock `query_profit_data` / `query_dupont_data`，已扩展支持多财务指标（`net_income`、`roe_avg`、`gp_margin` 等）及财报因子派生流水线；Tushare `income` 接口需要 2000 积分，本账号仍无权限。
- Baostock **没有修订版本链**——一个 `(code, statDate)` 只有一行，因此从该源进来的
  财务事实 `revision_id` 恒为 1，`RESTATED` 分支不会被它触发。这是数据源能力边界，不是 bug。
- 财务披露粒度是**日**不是**时**：`available_time <= as_of` 会把披露**当日**算作可得。
  回测若要求严格，业务上需另行约定「披露日次日生效」。
- Revision 只实现了「重述共存」，**未实现「撤回 / 失效」**：一条数据被撤回后如何表达
  "此后不再可见"仍未定义（软删标志或作废版本），留待后续版本。
- 血缘只做到"记录"，**尚未做成重放脚本**：按 `batch_id` 删除并重新拉取还需要一个
  工具，`params` 已具备重放所需的全部信息。
- `financial_fact.batch_id` 允许为空（V0.4 之前写入的行没有批次号），且该列未加
  外键约束。
- 行情域当前为 300 只股票池、417 个交易日、约 12.4 万行；价格为**未复权**数据，
  除权除息会造成价格跳空，尚未接入复权因子。
- 行情域尚未做增量调度与性能优化：摄入靠手动重跑，逐日串行请求。
- 中性化目前仅提供了成交额代理脚本（`scripts/research/run_neutralize.py`），完整的市值/行业中性化需等待 `daily_basic` 市值字段与行业分类数据补齐。
- **回测样本极短**：只有 **19 个非重叠调仓周期**，年化与 Sharpe 都不可外推
  （去掉最负的 2 期，总收益即从 −27.82% 翻为 +4.78%）；成本模型为对称近似，
  未区分卖出印花税与买入佣金。
- 退市或长期停牌的股票在最后 20 个交易日内没有前瞻收益，会被因子评价自动剔除。

## 因子研究结论

`mom_20d` 在当前样本上的完整结论见 [FINDINGS.md](FINDINGS.md)：
20 日动量呈**弱反转倾向**。rank IC 在两种可信口径（非重叠、Newey-West）下均显著为负，
但 Q5−Q1 多空价差在同样两种口径下都不显著，尚不足以支持"可交易策略"的结论。

非重叠回测（含 0–30bps 成本敏感性）给出同向结论：总收益在全费率区间**均为负**——
**问题不在成本，而在价差本身没有正收益**。

## Roadmap

| 版本 | 范围 | 状态 |
|---|---|---|
| V0.1 | 财务数据摄入、PIT 查询、幂等 | 已完成（tag `v0.1`） |
| V0.2 | 真实 Tushare 接入、行情数据域、两层校验 | 已完成（tag `v0.2`） |
| V0.3 | 因子计算与评价、参考数据快照、按日批量摄入与断点恢复、离线与回放两个 demo | 已完成（tag `v0.3`） |
| V0.4 | Revision 生命周期（重述共存）、数据血缘（`ingest_batch` + `batch_id`） | 已完成（tag `v0.4`） |
| V0.5 | 非重叠回测引擎（次日开盘成交）、交易成本与敏感性 | 已完成（tag `v0.5`） |
| V0.6 | 财务域接入 Baostock（季频）、流水线参数化、季频断点日志与回填脚本 | 已完成（tag `v0.6`） |
