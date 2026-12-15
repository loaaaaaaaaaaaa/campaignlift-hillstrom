# CampaignLift：数据优先、AI 辅助、可验证的分析工作流

## 0. 不可颠倒的总原则

**项目最初的想法必须来自人，不能由 AI 或某个数据集反过来决定。**

同时，工作流不是一条只能向前的直线，而是一个有状态、有门禁、可回退的闭环：

```text
人的业务想法 / 项目目标
→ AI 协助澄清问题与验收条件
→ 搜索候选数据并判断是否足以支撑项目
→ 数据合格性门禁
→ 熟悉数据集与字段含义
→ 定口径与口径冻结
→ 搜索并评估 GitHub Prompt
→ 低内存数据处理
→ 确定性统计 / 建模
→ AI 基于事实卡解释
→ 验证 / Eval / 人工决策
→ 沉淀并产生下一轮数据 / 实验需求
```

闭环关系：

```text
                     ┌──────── 换数据 / 缩小问题范围 ────────┐
人的想法 → 数据搜索 → 数据充足性门禁 ──通过──→ 数据熟悉与契约  │
                       │不通过                              │
                       └─────────────────────────────────────┘

数据熟悉与契约 → 定口径与冻结 ──有歧义/做不到──→ 回业务确认或补数据
                       │冻结
                       ↓
Prompt 搜索与适配 ──不适配──→ 改 Prompt / 回数据契约
                       ↓
低内存预处理 ──质量失败──→ 修复 / 停止 / 回数据源
                       ↓
确定性分析 → 事实卡 → LLM 解释 ──数字/引用不过关──→ 重算 / 重写 / 拒答
                       ↓
Verification / Eval ──不通过──→ Agent 重规划 / 改方法 / 回口径
                       ↓
人工确认与决策 → 复盘沉淀 → 新假设 / 新实验 / 新数据需求 → 回到阶段 0 或 1
```

状态流转：

```text
DRAFT
→ DATA_CHECKED
→ METRICS_FROZEN
→ PROMPT_ADAPTED
→ DATA_READY
→ ANALYZED
→ VERIFIED
→ APPROVED

任意阶段均可进入：
BLOCKED / REJECTED / NEEDS_HUMAN_REVIEW / NEEDS_MORE_DATA
```

自动重试必须有限：例如 Agent 最多重试 2 次；仍失败则转人工或拒答，不能无限循环。

禁止顺序：

```text
先看到某个热门数据集
→ 再围绕数据集硬编一个项目
→ 用 Prompt 直接生成看似高级的结论
```

本项目的人为起点是：

> 我想研究一封邮件营销活动中的三臂随机实验：男装邮件、女装邮件和不发邮件，对客户访问、购买与消费金额的增量效果，并在成本与预算约束下决定应该给谁发送什么。

AI 在这个起点之后参与，不替代业务 owner 定义目标。

---

## 1. 工作流总览

| 阶段 | 人负责 | AI / Agent 负责 | 代码负责 | 必经产出 |
|---|---|---|---|---|
| 0. 项目想法 | 提出业务目标和决策问题 | 澄清目标、边界、验收条件 | 无 | 项目问题卡 |
| 1. 数据发现与合格性门禁 | 确认数据范围、隐私、可接受局限 | 搜索 Kaggle/GitHub，比较字段与规模 | 轻量检查文件格式与 schema | 候选数据对比表、Gate 结论 |
| 2. 数据熟悉 | 确认字段含义、业务逻辑 | 解释 schema、标记待确认假设 | 只读表头、3–5 行样本、profile | 数据字典、数据 Profile |
| 3. 定口径与冻结 | 确认业务定义、分母、比较基准 | 提出候选口径、发现歧义、检查可实现性 | 生成口径注册表、自动检查字段覆盖 | 冻结版 Metric Registry |
| 4. GitHub Prompt 筛选与适配 | 确认是否适合当前任务 | 搜索高星 Prompt，评估适配度 | 单元测试 Prompt 输出契约 | Prompt 适配报告 |
| 5. 低内存预处理 | 确认清洗规则和异常处理 | 辅助生成校验规则与异常解释 | 分块/列裁剪/类型压缩/断言 | 清洗产物、质量报告 |
| 6. 确定性分析 | 确认统计假设和模型参数 | 选择 Skill、解释结果 | SQL/Python/统计/A-B/Uplift | 事实卡、图表、模型结果 |
| 7. 证据化解释 | 审核业务解释与动作 | 基于事实卡生成报告初稿 | 校验数字、分母、引用与因果 | 带证据的分析报告 |
| 8. Verification / Eval | 确认上线或继续实验 | 生成测试问题与错误案例 | 执行 Eval、对账、拒答检查 | Eval 报告与审计日志 |
| 9. 人工决策与沉淀 | 决策、审批、复盘 | 检索历史案例、整理总结 | 保存版本、参数与运行日志 | 决策记录、策略资产 |

---

## 2. 阶段 0：先固化人的项目想法

AI 需要先复述并确认以下信息，而不是直接给方案：

- 业务问题：三种邮件策略对访问、购买和消费金额的增量效果；
- 决策对象：每个客户应该收到男装邮件、女装邮件还是不发送；
- 决策约束：发送成本、毛利、预算、发送产能；
- 成功指标：增量访问、增量购买、增量消费、增量利润；
- 证据要求：真实三臂实验、统计显著、可复现、可审计；
- 边界：公开数据不是某家公司当前经营数据，成本与毛利必须标为假设。

验收：如果 AI 不能复述上述目标，不能进入数据搜索。

---

## 3. 阶段 1：搜索数据并做“数据是否足以支撑项目”的门禁

这一阶段必须先于 Prompt 搜索、EDA 和建模。

### 3.1 从项目想法反推硬性数据要求

| 项目要求 | 为什么必须有 |
|---|---|
| 真实 treatment/control 分组 | 要估计增量效应，而不只是预测高转化用户 |
| 至少两种实验动作与对照 | 支持多策略选择 |
| 客户级数据粒度 | 才能进行客户分层和 Uplift 圈人 |
| 实验前客户特征 | 防止结果泄漏，支持事前圈人 |
| visit / conversion 等二元结果 | 评估访问和购买漏斗 |
| 连续消费金额 | 评估收入与经营价值 |
| 足够样本量和合理组别规模 | 保证 A/B 与分层检验有统计功效 |
| 可合法获取、体积可控 | 能复现、能部署、无隐私问题 |

### 3.2 候选数据对比

| 候选数据 | 实验结构 | 漏斗 | 金额 | 规模 | 结论 |
|---|---|---|---|---|---|
| **Hillstrom Email Marketing** | 三臂真实随机实验 | `visit → conversion` | `spend` | 64,000 × 12，约 4 MB | **本项目首选：全部门槛通过** |
| Valuable Communication | treatment/control | 仅有产品使用结果 | 无金额 | 304 列、约 360 MB | 适合 Uplift，但缺少完整漏斗和金额 |
| Vanguard Digital Experience | Control/Test | 多步骤网页漏斗 | 无消费金额 | 中等体量 | 适合流程 A/B，不适合金额与预算决策 |
| MT-LIFT 美团优惠券 | 多 treatment 随机实验 | click/conversion | 无消费金额 | 554 万行 | 场景很好，但体量大且缺少金额 |
| Tinkoff Debit Cards | 无实验分组 | 申请/开户/首刷 | 无金额 | 小 | 无法做真实 A/B，最终未选用 |

### 3.3 数据合格性门禁

Hillstrom 的通过依据：

- 三组随机分配：男装邮件、女装邮件、无邮件；
- 64,000 客户、12 字段；
- 有实验前特征：`recency`、`history_segment`、`history`、`mens`、`womens`、`zip_code`、`newbie`、`channel`；
- 有实验后结果：`visit`、`conversion`、`spend`；
- 数据小、可快速复现、可部署；
- 能够完整支持 A/B、Uplift、预算策略和 AI 评测。

局限必须在项目开始前明确：

- 没有邮件成本、毛利和客户长期价值字段；
- 没有客户 ID，不能做跨表用户级拼接；
- 使用公开数据，不能冒充真实公司数据；
- `spend` 是消费金额，不是利润。

验收：如果候选数据不满足核心字段或实验结构，应停止，不进入后续阶段。

门禁结论与回退：

- `PASS`：关键字段、实验分组、样本量、结果口径均满足，才进入数据熟悉；
- `BLOCKED / NEEDS_MORE_DATA`：缺少 treatment、结果字段或样本量不足，回到“缩小问题 / 换数据”，禁止先写 Prompt 硬凑；
- `CONDITIONAL_PASS`：满足结构但存在明确局限，必须写入项目边界并由人确认后才能继续。

---

## 4. 阶段 2：熟悉 Hillstrom 数据构成

### 4.1 数据粒度

- 一行代表一个客户；
- 预计共 64,000 行；
- 无显式客户 ID；
- 每一行包含实验前特征、实验分组和实验后结果。

### 4.2 字段语义

| 组别 | 字段 | 业务含义 | 使用时点 |
|---|---|---|---|
| 实验动作 | `segment` | Mens E-Mail / Womens E-Mail / No E-Mail | 实验分配 |
| 事前画像 | `recency` | 最近购买距今时间 | 活动前 |
| 事前画像 | `history_segment` | 历史消费档位 | 活动前 |
| 事前画像 | `history` | 历史消费金额 | 活动前 |
| 事前画像 | `mens` | 历史是否有男装购买 | 活动前 |
| 事前画像 | `womens` | 历史是否有女装购买 | 活动前 |
| 事前画像 | `zip_code` | 城乡类型 | 活动前 |
| 事前画像 | `newbie` | 是否新客 | 活动前 |
| 事前画像 | `channel` | Phone / Web / Multichannel | 活动前 |
| 实验结果 | `visit` | 活动后是否访问 | 实验后，不可事前圈人 |
| 实验结果 | `conversion` | 活动后是否购买 | 实验后 |
| 实验结果 | `spend` | 消费金额 | 实验后 |

### 4.3 必须先记住的三个语义

1. `mens` / `womens` 是历史购买品类，不是客户生理性别。
2. “男装邮件”是邮件内容主题，不代表只发给男性。
3. `visit`、`conversion`、`spend` 都是实验后结果，严禁作为事前圈人条件。

### 4.4 只读方式熟悉数据

不要一开始把大表全部加载进模型上下文。第一阶段只读取：

1. 文件名、文件大小、修改时间；
2. 表头；
3. 前 5 行；
4. 数据类型、缺失数、唯一值数；
5. 分类字段取值和数值分布摘要。

本项目可先运行：

```powershell
cd D:\ChatGPT\实习\campaignlift
python scripts\validate_hillstrom.py
```

脚本输出：

- 行数、列数、重复行、缺失；
- 三组样本量；
- 三组 visit、conversion、spend 和客单价；
- 相对对照组的绝对提升、相对提升、95% CI 和 p-value；
- 输出与结果字段的一致性检查；
- JSON 形式的 `artifacts/hillstrom_profile.json`。

---

## 5. 阶段 3：定口径与口径冻结（关键门禁）

数据能读出来，不代表指标已经定义清楚。**必须先定口径、再分析；口径未冻结，任何图表、模型和 AI 报告都无效。**

### 5.1 口径注册表必须写清楚什么

每个指标必须记录：

- 指标 ID 与业务名称；
- 业务问题：用来支持什么决策；
- 分析粒度：客户 / 组别 / 时间段；
- 分析总体：哪些记录属于有效样本；
- 分子定义、分母定义；
- 过滤条件与排除条件；
- 缺失值、异常值、零值处理；
- 比较基准与组别；
- 统计方法、置信区间和多重校正；
- 单位、时间范围；
- 指标 owner；
- 版本号与状态：`draft / confirmed / frozen`。

口径注册示例：

```json
{
  "metric_id": "visit_rate",
  "name": "访问率",
  "numerator": "sum(visit == 1)",
  "denominator": "count(valid_customer_rows)",
  "grain": "experiment_arm",
  "population": "Hillstrom 全部有效客户记录",
  "missing_handling": "不做静默删除，异常时停止并报告",
  "comparison": "每个 treatment 对比 No E-Mail",
  "owner": "data_analyst",
  "version": "1.0",
  "status": "frozen"
}
```

### 5.2 Hillstrom 项目的建议口径

| 指标 | 分子 | 分母 | 用途 |
|---|---|---|---|
| `visit_rate` | `sum(visit == 1)` | 该组有效客户数 | 过程指标：是否产生访问 |
| `conversion_rate` | `sum(conversion == 1)` | 该组有效客户数 | 核心决策指标：是否购买 |
| `spend_per_customer` | `sum(spend)` | 该组有效客户数 | 经济结果：包含未购买者的总体人均消费 |
| `aov_among_converters` | `sum(spend)` | `sum(conversion == 1)` | 诊断指标：转化客户客单价 |
| `absolute_lift` | treatment metric | 减 control metric | 与无邮件对照的绝对增量 |
| `relative_lift` | absolute_lift | control metric | 相对对照组的提升比例 |
| `incremental_spend` | treatment spend 均值 | 减 control spend 均值 | 经济增量 |

实验口径约定：

- 实验总体：数据集中全部有效客户，不因为 `visit=0` 或 `conversion=0` 预先删掉；
- 比较基准：`No E-Mail` 对照；
- `visit`、`conversion` 用组内全体客户作分母；
- `spend` 中 0 是有效业务值，不能按缺失处理；
- 如果出现 `conversion=1` 但 `visit=0`，必须先报告与确认，不允许悄悄修正或删除；
- 小样本子群必须设最小样本阈值，未达阈值只能描述或标为样本不足，不能据此做强结论；
- 三组两两比较和分层分析使用多重比较控制；
- `conversion_rate` 与 `spend_per_customer` 作为主要经营结果时，要在分析前确定主次或做相应校正，不能事后挑一个显著的讲；
- 邮件发送成本、毛利、CAC 不在数据中，只能作为标注清晰的经营假设。

### 5.3 定口径的闭环

```text
AI 提出候选口径
→ 程序检查字段是否可计算
→ 指标 owner 确认业务含义
→ 发现歧义则回业务确认或补数据
→ 冻结 metric_registry.json
→ 后续任何口径变更必须升级版本并重跑下游结果
```

定口径时至少追问：

1. 总体是谁？是否包含未访问者？
2. 分母是全体客户、访问者还是转化者？
3. 0 是有效值还是缺失？
4. 对照组是谁？
5. 比较的是绝对提升还是相对提升？
6. 哪些字段是实验前、哪些是实验后？
7. 多个主指标如何避免事后挑选？
8. 口径改动后哪些模型、图表和报告需要重算？

验收：只有状态为 `METRICS_FROZEN` 且 owner 已确认后，才能开始 Prompt 适配、EDA 和建模。

---

## 6. 阶段 4：先找 GitHub Prompt，再做 Prompt 适配演示

### 5.1 已筛选的 GitHub Prompt 来源

| 仓库 | 规模/Star | 可借鉴内容 | 适配问题 |
|---|---:|---|---|
| [ai-boost/awesome-prompts](https://github.com/ai-boost/awesome-prompts) | 约 9.5k Star | Data Analyst：SQL、A/B testing、cohort、metrics、统计严谨性 | 通用角色 Prompt，不含 Hillstrom 字段与防泄漏规则 |
| [travistangvh/ChatGPT-Data-Science-Prompts](https://github.com/travistangvh/ChatGPT-Data-Science-Prompts) | 约 1.6k Star | Explore Data、Train Classification、Feature Engineering、A/B Testing Steps、Validate Column | 指令较宽泛，可能直接加载整表、未要求 JSON 或防泄漏 |
| [aj-geddes/useful-ai-prompts](https://github.com/aj-geddes/useful-ai-prompts) | 约 400 Star | `data-analysis-expert.md` 的 role/context/task/constraints/quality criteria 结构 | 主要面向 EDA 与报告，不适合精确定义预处理；其示例输出中含虚构数值，不能直接照搬 |
| [f/prompts.chat](https://github.com/f/prompts.chat) | 约 180k Star | 通用角色 Prompt 库 | 太通用，需要严格改写 |
| [dair-ai/Prompt-Engineering-Guide](https://github.com/dair-ai/Prompt-Engineering-Guide) | 约 80k Star | 结构化输出、少样本、RAG、Agent、评测方法 | 方法和框架，不是现成的数据集处理 Prompt |

### 5.2 适配测试结论

对 Hillstrom 预处理任务，以上原始 Prompt **没有一个是开箱即用的 100% 适配**：

- 有的只适合 EDA，不适合数据质量与预处理契约；
- 有的输出自然语言报告，不可程序化执行；
- 有的没有“只读头部/样本”“防结果泄漏”“低内存”约束；
- 有的示例会写出未经真实数据验证的数字。

因此，将“100% 契合”定义为：**经过以下 8 项适配检查全部通过**。

| 检查项 | 通过条件 |
|---|---|
| 字段完全匹配 | 12 个字段全部正确，不编造字段 |
| 粒度明确 | 明确一行一个客户 |
| 事前/事后隔离 | `visit`/`conversion`/`spend` 不进入事前特征 |
| 低内存 | 先读表头与 5 行，再按需分块/列裁剪 |
| 输出契约 | 必须返回严格 JSON，可被程序校验 |
| 计算边界 | LLM 不计算数值，只调用确定性脚本 |
| 异常与拒答 | 字段缺失、样本不足时停止并报告 |
| 可验证 | 输出可被自动检查和单元测试 |

适配后的 Prompt 见：

`prompts/00_dataset_onboarding.md`

### 5.3 Prompt 演示方式

输入给 AI 的不是整张表，而是：

```json
{
  "dataset_name": "Hillstrom Email Marketing",
  "file": "data/raw/hillstrom.csv",
  "row_count": 64000,
  "schema": [
    {"name": "recency", "dtype": "int", "role": "pre_treatment"},
    {"name": "history_segment", "dtype": "category", "role": "pre_treatment"},
    {"name": "history", "dtype": "float", "role": "pre_treatment"},
    {"name": "mens", "dtype": "int", "role": "pre_treatment"},
    {"name": "womens", "dtype": "int", "role": "pre_treatment"},
    {"name": "zip_code", "dtype": "category", "role": "pre_treatment"},
    {"name": "newbie", "dtype": "int", "role": "pre_treatment"},
    {"name": "channel", "dtype": "category", "role": "pre_treatment"},
    {"name": "segment", "dtype": "category", "role": "treatment"},
    {"name": "visit", "dtype": "int", "role": "post_treatment"},
    {"name": "conversion", "dtype": "int", "role": "post_treatment"},
    {"name": "spend", "dtype": "float", "role": "post_treatment"}
  ],
  "sample_rows": ["最多 5 行，用于格式确认"],
  "user_goal": "在低内存和高准确校验下完成 Hillstrom 数据接入、质量审计与预处理计划"
}
```

AI 应返回 JSON：

```json
{
  "dataset_summary": {},
  "grain": "one row per customer",
  "semantic_groups": {
    "pre_treatment": [],
    "treatment": [],
    "post_treatment": []
  },
  "quality_checks": [],
  "memory_plan": {
    "llm_context": "schema + profile + max 5 sample rows",
    "full_scan": "chunked read or column pruning",
    "do_not_send_raw_data": true
  },
  "preprocessing_plan": [],
  "leakage_warnings": [],
  "open_questions": []
}
```

然后由代码执行：

1. `validate_hillstrom.py`；
2. 校验 AI 输出 JSON 的字段和值；
3. 对比 AI 的字段解释与真实 schema/profile；
4. 记录 AI 错例和修正结果；
5. 确认真实文件后才将 Prompt 标为通过。

注意：**在真实 CSV 尚未运行前，不能宣称 Prompt 100% 通过；只能宣称它满足设计契约，待真实数据验收。**

Prompt 不适配时的回退：

- 字段解释错 → 回阶段 2 重新熟悉数据；
- 输出无法程序校验 → 修改 Prompt 的 JSON 契约并重新单测；
- 出现结果泄漏或口径冲突 → 回阶段 3 检查冻结口径；
- 真实 CSV 验证失败 → 停止后续分析，不得用自然语言绕过报错。

---

## 7. 阶段 5：低内存、快速、可复现的数据处理

### 6.1 低内存读取策略

1. **先读元信息**：文件大小、列名、前 5 行；
2. **只加载必要列**：例如首轮校验只读取 12 列和关键类型；
3. **压缩数据类型**：
   - 0/1 字段用 `int8`；
   - 低基数分类用 `category`；
   - 金额用 `float32/float64`，根据精度要求选择；
4. **大文件分块读取**：`pd.read_csv(..., chunksize=50000)`；
5. **重复使用中间结果**：清洗后的数据保存为 Parquet/Feather；
6. **需要扫描大表时优先 DuckDB/Polars**，只做聚合，不把全表送回 Python 内存和 LLM；
7. **LLM 上下文永远只放 schema、profile、聚合结果和少量样本**。

Hillstrom 本身只有约 4 MB、64,000 行，但仍按上述规范处理，方便迁移到更大数据。

数据质量失败时的回退：

- 字段错位或缺失 → 停止或回数据源修复；
- 实验分组标签不完整 → 回数据门禁 / 补数据；
- 结果字段明显矛盾 → 回到口径定义并请业务确认；
- 修复规则必须写入日志，禁止静默修正。

### 6.2 快速执行策略

- 先做数据质量断言，不合格立即停止；
- 一次读取，复用 DataFrame，避免重复 `read_csv`；
- 向量化 Pandas/NumPy，不写逐行循环；
- 固定随机种子 `random_state=42`；
- 小样本测试先跑，再全量执行；
- 统计模型优先用已安装的 NumPy/SciPy/scikit-learn/statsmodels；
- 结果和过程摘要缓存到 `artifacts/`，避免重复计算。

### 6.3 “百分之一万准确”的正确实现方式

任何真实统计或模型都无法承诺字面上的“百分之一万准确”；能够保证的是**对确定的计算过程做到可验证、可复算、可追溯**：

1. **数字不经过 LLM 计算**：全部由 Python/SQL 计算；
2. **声明式断言**：行数、字段、类型、取值范围、缺失、重复、分组覆盖；
3. **双路径对账**：Pandas 计算与 SQLite/SQL 计算互相核对；
4. **结果守恒**：三组人数之和等于总行数，总 spend 等于各组 sum 之和；
5. **一致性检查**：例如 `conversion=1` 但 `visit=0`、`spend>0` 但 `conversion=0`；
6. **固定版本与种子**：数据 SHA-256、代码 commit、随机种子、模型参数；
7. **单元测试**：正常路径、空值、重复、边界值、类别缺失；
8. **Eval 验证**：AI 输出的每个数字必须能匹配工具结果；
9. **人工审批**：涉及成本、毛利、预算与策略上线前必须确认。

准确性分两类：

- 计数、比例、分组差异等确定性结果：以 100% 与源表/程序对账一致为验收标准；
- 模型预测、CATE、Uplift 和 ROI：属于统计估计，应报告置信区间和假设，不能称为 100% 准确。

---

## 8. 阶段 6：确定性分析与 AI 的职责

### 代码负责

- 数据质量与预处理；
- 样本量、SRM、协变量平衡；
- visit/conversion/spend 指标和置信区间；
- ATE、CATE、Qini/AUUC；
- 预算分配与敏感性分析；
- 事实卡、证据 ID 和数字对账。

### AI 负责

- 解释字段、发现潜在风险；
- 选择分析 Skill 和工具；
- 基于事实卡写异常解释和报告初稿；
- 提出后续假设与实验建议；
- 发现和报告自身不确定之处。

### AI 不负责

- 编造字段、结果或成本；
- 修改指标分母；
- 重算统计量；
- 把观察性结果写成因果；
- 自动修改策略或发送邮件。

分析与证据不足时的回退：

- 样本量/功效不足 → 停止强结论，退回补充数据或改为描述性分析；
- 关键口径缺失 → 回阶段 3；
- 方法假设不满足 → 更换统计方法或降级结论；
- Uplift 策略在独立验证中不优于基线 → 不做全量推广，回到假设与特征；
- 所有分析结果登记为 `ANALYZED`，必须通过 Verifier 后才能进入 `VERIFIED`。

---

## 9. 阶段 7–8：Verification、Eval、人工决策与交付验收

需要至少建立：

- Schema 问答集：AI 是否能正确解释 12 个字段；
- SQL/指标问题集：标准答案由代码生成；
- 结果一致性测试：AI 回答每个数字是否来自工具输出；
- 安全拒答集：问不存在字段或未被验证的因果时能否拒答；
- 污染测试：故意给错 schema 或漏列，系统应停止并报告；
- 运行验收：固定输入能否得到一致输出，耗时和内存是否在预算内。

Eval 不通过时的固定处理：

- 数字与工具结果不一致 → 重新执行工具并重写；
- 分母或口径错误 → 回阶段 3 检查冻结口径；
- 结论缺少证据或引用 → 重写为有证据版本；
- 无法验证的因果结论 → 降级为假设或拒答；
- 连续重试仍失败 → 标记 `NEEDS_HUMAN_REVIEW` 或 `REJECTED`，不进入报告；
- 人工确认后才从 `VERIFIED` 进入 `APPROVED`，并把新发现回流到下一轮数据与实验需求。

最终交付必须包含：

1. 数据来源、数据契约与合格性报告；
2. Prompt 来源、适配评分和测试结果；
3. 可复现预处理脚本与内存/耗时报告；
4. 实验有效性报告与指标事实卡；
5. Uplift 模型和策略模拟结果；
6. AI 解释报告与 Eval 结果；
7. 所有假设、限制与人工确认记录。

---

## 10. 一句话版本

> **先由人确定业务问题，再验证数据是否足够；数据通过门禁后，先定口径并冻结，才适配 Prompt 和低内存处理；指标与模型由确定性代码运行，LLM 只基于事实卡解释；验证、Eval、人工审批和复盘形成闭环，任何失败都要回退到数据、口径、方法或重新规划，而不是硬着头皮向下跑。**

