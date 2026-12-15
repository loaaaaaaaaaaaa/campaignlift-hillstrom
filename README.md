# CampaignLift

> 基于 64,000 位客户的 Hillstrom 三臂随机邮件实验，构建从数据门禁、因果分析、Uplift 建模到预算策略模拟的可复现营销决策项目。

**在线项目页面：** <https://loaaaaaaaaaaaa.github.io/campaignlift-hillstrom/>

[![Python](https://img.shields.io/badge/Python-3.11-173F5F)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-0D7C73)](https://streamlit.io/)
[![Verification](https://img.shields.io/badge/Verification-11%2F11-16836E)](#验证与审计)
[![Metric Registry](https://img.shields.io/badge/Metric_Registry-v1.0.1-D98A2B)](config/metric_registry.json)

## 项目入口

- [项目分析说明](docs/portfolio_story.md)
- [指标口径人工确认记录](docs/human_confirmation_record.md)
- [完整分析报告](artifacts/analysis_report.md)
- [Streamlit Dashboard](app.py)

## 项目摘要

项目回答三个问题：男装邮件、女装邮件和不发送邮件哪种更有效；男装与女装谁更强；个性化 Uplift 是否值得替代静态策略。

| 核心结果 | 数值 |
|---|---:|
| 数据与随机性 | 64,000 位客户；SRM p = 0.9037；最大 \|SMD\| = 0.0164 |
| 男装邮件 vs 不发送 | 转化率 +0.68 个百分点；人均消费 +$0.77 |
| 女装邮件 vs 不发送 | 转化率 +0.31 个百分点；人均消费 +$0.42 |
| 男装 vs 女装 | 转化率 +0.37 个百分点；人均消费 +$0.35 |
| 个性化推广门禁 | **未通过**：探索性模型未可靠超过全量男装邮件 |

当前判断：男装邮件作为继续验证的静态基准；个性化 T-learner 保留为探索性结果，不进入推广。全样本与测试集差异、负 Qini、模型选择平局和 MDE 均在报告与 Dashboard 中单独说明。

项目记录完整分析过程：AI 辅助起草候选口径，项目 owner 确认七项决定后冻结；随后验证实验可信度，用独立测试集检验个性化价值，并对成本、毛利和结论边界作明确说明。

## Dashboard

```powershell
cd D:\ChatGPT\实习\campaignlift
streamlit run app.py
```

Dashboard 包含 5 个页面：

1. 结论总览
2. 实验可信度
3. 增量效果
4. Uplift 与策略
5. 审计与边界

## 图表预览

### 先证明随机实验可信

![实验有效性](artifacts/figures/01_experiment_validity.png)

### 邮件带来的增量

![增量效果](artifacts/figures/02_incremental_effects.png)

### 男装与女装头对头比较

![男装对比女装](artifacts/figures/03_mens_vs_womens.png)

### 个性化策略的成本-毛利敏感性

![策略敏感性](artifacts/figures/04_policy_sensitivity.png)

## 方法设计

```text
人的业务问题
→ 数据质量门禁
→ SRM / SMD / 结果守恒
→ 冻结指标口径
→ 确定性统计与 Bootstrap
→ 仅实验前特征的 Uplift 模型
→ 独立测试集与 DR 策略评估
→ 成本/毛利敏感性
→ Pandas / SQLite 双路径核验
→ 报告与 Dashboard
```

关键约束：

- `visit`、`conversion`、`spend` 是实验后结果，禁止进入事前特征；
- `spend=0` 是有效值，保留在全体客户分母中；
- `spend` 是消费金额，不是利润；
- 邮件成本、毛利率和长期价值均为显式假设；
- 没有客户 ID，因此精确重复记录不能擅自删除；
- 模型选择、策略评估与敏感性模拟不得把测试集当作调参集。

## 验证与审计

- [冻结版指标注册表](config/metric_registry.json)：`METRICS_FROZEN`，版本 `1.0.1`
- [预处理报告](artifacts/preprocessing_report.json)：11/11 项数据检查通过
- [实验事实卡](artifacts/experiment_facts.json)：SRM、SMD、增量、置信区间与 Holm 校正
- [Uplift 事实卡](artifacts/uplift_policy_facts.json)：模型选择、测试集评估与 12 个情景
- [验证报告](artifacts/verification_report.json)：Pandas 与 SQLite 双路径核验 11/11 通过（含人工确认记录核验）

## 一键复现

原始文件位于 `data/raw/hillstrom.csv.gz`：

```powershell
cd D:\ChatGPT\实习\campaignlift
python scripts\download_hillstrom.py
python scripts\prepare_hillstrom.py
python scripts\analyze_experiment.py
python scripts\model_uplift.py
python scripts\verify_artifacts.py
python scripts\build_report.py
python scripts\build_portfolio_assets.py
```

## 数据来源

数据为 Kevin Hillstrom / MineThatData 的公开邮件营销随机实验，当前文件来自 scikit-uplift 的公开镜像。

- 数据规模：64,000 行 × 12 列
- 文件大小：443,070 bytes
- SHA-256：`bab6578f60db5d792f1c2372c502f029152a5249cf5ea84390f3b7f885d7234f`
- 公开说明：[TensorFlow Datasets - Hillstrom](https://www.tensorflow.org/datasets/catalog/hillstrom)

## 项目文档

- [业务口径与项目边界](docs/project_scope.md)
- [指标口径人工确认记录](docs/human_confirmation_record.md)
- [数据契约](docs/data_contract.md)
- [AI 数据分析工作流](docs/ai_data_workflow.md)
- [Hillstrom 数据接入 Prompt](prompts/00_dataset_onboarding.md)
- [Hillstrom 指标口径定义与冻结 Prompt](prompts/01_metric_alignment.md)
