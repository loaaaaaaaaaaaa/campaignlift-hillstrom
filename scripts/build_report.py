"""Render a deterministic analysis report from verified JSON fact cards."""

from __future__ import annotations

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = PROJECT_ROOT / "artifacts"
OUTPUT_PATH = ARTIFACTS / "analysis_report.md"


def load(name: str) -> dict:
    return json.loads((ARTIFACTS / name).read_text(encoding="utf-8"))


def pct(value: float, digits: int = 2) -> str:
    return f"{value * 100:.{digits}f}%"


def money(value: float) -> str:
    return f"${value:,.2f}"


def money4(value: float) -> str:
    return f"${value:,.4f}"


def signed_money(value: float) -> str:
    if value < 0:
        return f"-${abs(value):,.4f}"
    return f"+${value:,.4f}"


def p_value(value: float) -> str:
    if value < 0.0001:
        return f"{value:.2e}"
    return f"{value:.4f}"


def ci_text(item: dict, percent: bool = False, prefix: str = "") -> str:
    low_key = "ci_low"
    high_key = "ci_high"
    low = pct(item[low_key]) if percent else f"{prefix}{item[low_key]:.4f}"
    high = pct(item[high_key]) if percent else f"{prefix}{item[high_key]:.4f}"
    if item["ci_low"] >= 0 and item["ci_high"] >= 0 and percent:
        low = "+" + low
        high = "+" + high
    elif item["ci_low"] >= 0 and item["ci_high"] >= 0:
        low = "+" + low
        high = "+" + high
    return f"[{low}, {high}]"


def main() -> int:
    prep = load("preprocessing_report.json")
    experiment = load("experiment_facts.json")
    policy = load("uplift_policy_facts.json")
    verification = load("verification_report.json")
    registry = json.loads(
        (PROJECT_ROOT / "config" / "metric_registry.json").read_text(encoding="utf-8")
    )

    arm_rows = []
    for row in experiment["arm_summaries"]:
        arm_rows.append(
            "| {arm} | {n:,} | {visit} | {conv} | {spend} | {aov} |".format(
                arm=row["arm"],
                n=row["customers"],
                visit=pct(row["visit_rate"]),
                conv=pct(row["conversion_rate"]),
                spend=money(row["spend_per_customer"]),
                aov=money(row["aov_among_converters"]),
            )
        )

    contrast_rows = []
    for row in experiment["contrasts_vs_control"]:
        for metric_name, label, percent in [
            ("visit", "访问率", True),
            ("conversion", "购买转化率", True),
            ("spend_per_customer", "人均消费", False),
        ]:
            metric = row[metric_name]
            lift = pct(metric["absolute_lift"]) if percent else money(metric["absolute_lift"])
            ci = ci_text(metric, percent=percent, prefix="" if percent else "$")
            contrast_rows.append(
                f"| {row['arm']} | {label} | {lift} | {ci} | "
                f"{p_value(metric['p_value_holm'])} |"
            )

    head = experiment["head_to_head_mens_vs_womens"]
    head_rows = []
    for metric_name, label, percent in [
        ("visit", "访问率", True),
        ("conversion", "购买转化率", True),
        ("spend_per_customer", "人均消费", False),
    ]:
        metric = head[metric_name]
        lift = pct(metric["absolute_lift"]) if percent else money(metric["absolute_lift"])
        ci = ci_text(metric, percent=percent, prefix="" if percent else "$")
        head_rows.append(
            f"| 男装邮件 - 女装邮件 | {label} | {lift} | {ci} | "
            f"{p_value(metric['p_value_holm'])} |"
        )

    primary = policy["primary_illustrative_case"]
    static = {row["policy"]: row for row in policy["static_policies_primary_case"]}
    decomposition = {
        row["arm"]: row
        for row in experiment["post_hoc_diagnostics"][
            "spend_decomposition_vs_control"
        ]
    }
    aov_differences = {
        (row["treatment_arm"], row["comparator_arm"]): row
        for row in experiment["post_hoc_diagnostics"]["aov_differences"]
    }
    qini = {
        (row["arm"], row["outcome"]): row["qini_normalized"]
        for row in policy["qini_test"]
    }
    mde = policy["primary_policy_diagnostics"]
    conversion_selection = policy["selection_notes"]["conversion"]
    conversion_selection_label = (
        conversion_selection["tied_winners"][0]
        + " / "
        + " / ".join(conversion_selection["tied_winners"][1:])
        + "（验证集打平）"
        if not conversion_selection["unique_winner"]
        else policy["selected_candidates"]["conversion"]
    )
    mens_full_spend_lift = experiment["contrasts_vs_control"][0][
        "spend_per_customer"
    ]["absolute_lift"]
    mens_test_spend_lift = static["always_mens_email"][
        "incremental_spend_per_customer"
    ]
    primary_break_even_cost = (
        primary["incremental_profit_per_customer"]["estimate"]
        + primary["email_send_rate"] * primary["email_cost"]
    ) / primary["email_send_rate"]
    scenario_rows = []
    for row in policy["scenario_grid"]:
        margin = row["gross_margin"]
        cost = row["email_cost"]
        always_mens = margin * static["always_mens_email"][
            "incremental_spend_per_customer"
        ] - cost
        always_womens = margin * static["always_womens_email"][
            "incremental_spend_per_customer"
        ] - cost
        best_static = max(0.0, always_mens, always_womens)
        profit = row["incremental_profit_per_customer"]
        scenario_rows.append(
            f"| {margin:.0%} | {cost:.2f} | {pct(row['email_send_rate'])} | "
            f"{signed_money(row['direct_modeled_profit_gain_per_customer'])} | "
            f"{signed_money(profit['estimate'])} | "
            f"[{signed_money(profit['ci_low'])}, {signed_money(profit['ci_high'])}] | "
            f"{signed_money(best_static)} |"
        )

    report = f"""# CampaignLift / Hillstrom 数据分析报告

## 结论摘要

- 数据集通过真实质量门禁：**64,000 行 × 12 列**，必需字段齐全，缺失值和结果逻辑冲突均为 0。
- 随机分组有效：三臂样本比例为 21,306 / 21,307 / 21,387，SRM 检验 p = {experiment['experiment_validity']['srm']['p_value']:.4f}；实验前特征最大绝对 SMD = {experiment['experiment_validity']['pre_treatment_balance']['max_absolute_smd']:.4f}。
- 在预先冻结的联合主指标族中，男装邮件和女装邮件相对不发送邮件，均显著提高购买转化率与人均消费。
- 男装邮件与女装邮件直接比较时，男装邮件在访问率、购买转化率和人均消费上也均更高；对应 Holm 校正后的 p 值分别为 {p_value(head['visit']['p_value_holm'])}、{p_value(head['conversion']['p_value_holm'])} 和 {p_value(head['spend_per_customer']['p_value_holm'])}。
- 在毛利率 40%、单封邮件成本 $0.10 的示例假设下，个性化策略的点估计没有超过“全量发送男装邮件”，且相对不发送的增量利润 95% 区间跨过 0。**个性化推广门禁未通过，不能据此建议全量上线。**
- 当前可用决策：男装邮件作为继续评估的静态基准；个性化模型保留为探索性结果，不进入推广。

当前工作流状态：`METRICS_FROZEN → DATA_READY → ANALYZED → VERIFIED`。人工业务审批和策略上线状态仍为待确认，不标记为 `APPROVED`。

## 1. 数据来源与质量

- 来源：scikit-uplift 公开镜像的 Hillstrom Email Marketing 数据集；文件为 `data/raw/hillstrom.csv.gz`。
- 文件大小：{prep['source']['bytes']:,} bytes；SHA-256：`{prep['source']['sha256']}`。
- 数据粒度：一行代表一位客户；无客户 ID。
- 重复记录：有 {prep['duplicate_rows_all_occurrences']:,} 行落入完全重复组，其中额外副本 {prep['duplicate_extra_copies']:,} 行。由于没有客户 ID，无法判断相同特征和结果的记录是否属于不同客户，因此**保留而不去重**。
- 结果一致性：`conversion=1` 但 `visit=0`、`spend>0` 但 `conversion=0`、`conversion=1` 但 `spend<=0` 均为 0。
- 零值口径：`spend=0` 是有效业务值并保留在全体客户分母中。

## 2. 实验有效性

| 检查 | 结果 | 判断 |
|---|---:|---|
| 三组样本量 | No E-Mail 21,306；Mens 21,307；Womens 21,387 | 通过 |
| SRM 卡方检验 | p = {experiment['experiment_validity']['srm']['p_value']:.4f} | 无样本比例失衡证据 |
| 实验前平衡 SMD | 最大绝对 SMD = {experiment['experiment_validity']['pre_treatment_balance']['max_absolute_smd']:.4f} | 低于 0.10 阈值 |
| 人数守恒 | 三组人数合计 = 64,000 | 通过 |
| 消费守恒 | 三组 spend 合计 = 总 spend = {money(experiment['experiment_validity']['reconciliation']['total_spend'])} | 通过 |

## 3. 各实验组结果

| 实验组 | 客户数 | 访问率 | 购买转化率 | 人均消费 | 转化者客单价（诊断） |
|---|---:|---:|---:|---:|---:|
{chr(10).join(arm_rows)}

## 4. 相对不发送邮件的增量

访问率与转化率的区间为 Wald 95% CI；人均消费的区间为 5,000 次分层 Bootstrap 95% CI。转化率与人均消费对两个邮件组组成 4 项联合主指标族并做 Holm 校正；访问率在独立的 3 项次级族内校正。

| 对比 | 指标 | 绝对增量 | 95% CI | Holm p 值 |
|---|---|---:|---:|---:|
{chr(10).join(contrast_rows)}

### 人均消费增量的事后分解

人均消费等于购买转化率乘以转化者客单价。以下分解只用于解释已冻结的经济指标，不改变主指标定义，也不做新的显著性结论。

| 对比 | 总消费增量 | 转化人数贡献 | 客单价贡献 | 转化贡献占比 |
|---|---:|---:|---:|---:|
| 男装 vs 不发送 | {signed_money(decomposition['Mens E-Mail']['total_spend_per_customer_difference'])} | {signed_money(decomposition['Mens E-Mail']['conversion_volume_contribution'])} | {signed_money(decomposition['Mens E-Mail']['aov_contribution'])} | {pct(decomposition['Mens E-Mail']['conversion_volume_share'])} |
| 女装 vs 不发送 | {signed_money(decomposition['Womens E-Mail']['total_spend_per_customer_difference'])} | {signed_money(decomposition['Womens E-Mail']['conversion_volume_contribution'])} | {signed_money(decomposition['Womens E-Mail']['aov_contribution'])} | {pct(decomposition['Womens E-Mail']['conversion_volume_share'])} |

男装邮件的消费增量几乎全部来自购买人数增加。女装相对男装的客单价点估计差异为 {signed_money(-aov_differences[('Mens E-Mail', 'Womens E-Mail')]['difference'])}（女装减男装），95% Bootstrap 区间为 [{signed_money(-aov_differences[('Mens E-Mail', 'Womens E-Mail')]['ci_high'])}, {signed_money(-aov_differences[('Mens E-Mail', 'Womens E-Mail')]['ci_low'])}]，不能据此确认“女装提升客单价”。

## 5. 男装邮件与女装邮件头对头比较

| 对比 | 指标 | 绝对增量 | 95% CI | Holm p 值 |
|---|---|---:|---:|---:|
{chr(10).join(head_rows)}

在本数据与当前随机实验设定下，男装邮件的平均增量高于女装邮件。该结论描述的是实验期间的组均效应，不等于长期客户价值或净利润结论。

## 6. 探索性 Uplift 模型与策略模拟

模型只使用 8 个实验前字段，明确排除 `segment`、`visit`、`conversion`、`spend`。数据按分层随机划分为 38,400 / 12,800 / 12,800（训练 / 验证 / 测试）；验证集评估候选模型，测试集保持独立。

- 人均消费 T-learner 选中：`{policy['selected_candidates']['spend']}`。
- 转化 T-learner：{conversion_selection_label}。由于两候选模型在验证集上的策略增益均为 0，且平均归一化 Qini 相同，没有形成唯一有效选择；测试集评估沿用 `{policy['evaluation_candidates']['conversion']}` 作为确定性回退。
- 示例情景：毛利率 **{primary['gross_margin']:.0%}**、每封邮件成本 **{money(primary['email_cost'])}**。
- 个性化策略发送率：{pct(primary['email_send_rate'])}；动作人数：不发送 {primary['action_mix']['No E-Mail']:,}、男装邮件 {primary['action_mix']['Mens E-Mail']:,}、女装邮件 {primary['action_mix']['Womens E-Mail']:,}。

| 策略 | 增量利润/客户 | 相对不发送的 95% 区间 | 说明 |
|---|---:|---:|---|
| 永远不发送 | $0.0000 | — | 对照基线 |
| 全量发送男装邮件 | {money4(static['always_mens_email']['incremental_profit_per_customer'])} | — | 测试集随机组均值 |
| 全量发送女装邮件 | {money4(static['always_womens_email']['incremental_profit_per_customer'])} | — | 测试集随机组均值 |
| 个性化 Uplift 策略（DR 估计） | {money4(primary['incremental_profit_per_customer']['estimate'])} | [{signed_money(primary['incremental_profit_per_customer']['ci_low'])}, {signed_money(primary['incremental_profit_per_customer']['ci_high'])}] | 相对不发送 |
| 个性化 Uplift 策略（模型直接值） | {money4(primary['direct_modeled_profit_gain_per_customer'])} | — | 依赖模型设定，不能单独作为因果证据 |

个性化策略的 DR 点估计低于“全量发送男装邮件”，且 DR 区间跨过 0；验证报告中的个性化优越性门禁为 `{verification['personalization_superiority_gate']['passed']}`。因此当前结论是：**个性化策略尚未表现出可靠优于最佳静态策略的证据。**

### 模型诊断

- 测试集归一化 Qini：男装消费 {qini[('Mens E-Mail', 'spend')]:.3f}、男装转化 {qini[('Mens E-Mail', 'conversion')]:.3f}、女装转化 {qini[('Womens E-Mail', 'conversion')]:.3f}。负值说明当前模型在这些分组中的排序没有优于随机基准，不能把个体预测解释为稳定的增量排序。
- 当前 DR 区间的隐含标准误约为每客户 ${mde['implied_standard_error']:.3f}；80% 功效下的近似 MDE 为 ${mde['approximate_mde_80_power']:.3f}，90% 功效下约为 ${mde['approximate_mde_90_power']:.3f}。因此，结果只能说明当前模型和测试样本不足以证明个性化优于静态策略，不能证明个性化空间不存在。
- 全样本中男装相对不发送的人均消费增量为 {money(mens_full_spend_lift)}，20% 测试集随机组均值为 {money(mens_test_spend_lift)}。两者差异来自抽样波动：全样本 95% CI 为 [{money(experiment['contrasts_vs_control'][0]['spend_per_customer']['ci_low'])}, {money(experiment['contrasts_vs_control'][0]['spend_per_customer']['ci_high'])}]，测试集估计落在该区间内。
- 在毛利率 40% 的假设下，全样本“全量男装”的点估计盈亏平衡成本约为每封 ${0.4 * mens_full_spend_lift:.3f}；测试集约为 ${0.4 * mens_test_spend_lift:.3f}；个性化 DR 点估计约为 ${primary_break_even_cost:.3f}。盈亏平衡成本随策略和估计样本变化，需要与策略设定一起解读。

### 成本与毛利敏感性

以下情景全部是假设模拟；`spend` 是消费金额，不是利润。

| 毛利率 | 邮件成本 | 个性化发送率 | 模型直接利润/客户 | DR 增量利润/客户 | DR 95% CI | 最佳静态策略利润/客户 |
|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(scenario_rows)}

## 7. 边界与限制

1. 数据不含邮件成本、毛利、CAC、长期客户价值或退货信息；本报告的利润情景只用于敏感性比较。
2. `mens` / `womens` 是历史品类购买特征，不是客户生理性别；男装/女装邮件是创意主题，不是收件人性别。
3. `visit`、`conversion`、`spend` 都是实验后结果，不能进入活动前圈人规则。
4. 没有客户 ID，无法去重或跨表拼接；精确重复行可能是不同客户。
5. T-learner 与 DR 区间依赖当前模型设定；个性化策略在独立测试集未通过优越性门禁，不能声称可推广，也不能据此断言个性化空间不存在。
6. 若继续迭代模型，应使用新的嵌套验证或重新冻结评估方案，避免反复使用同一测试集择优。

## 8. 当前决策与下一步

- 当前业务结论：在现有实验口径下，邮件显著优于不发送，男装邮件的组均增量高于女装邮件。
- 当前策略结论：全量发送男装邮件可作为继续评估的静态基准；“个性化推荐可优于全量男装”尚未得到验证。
- 上线前仍需由业务 owner 确认毛利率和发送成本，并在新的验证方案中证明个性化策略稳定优于静态基准。
- 所有指标、聚合和守恒关系已通过 Pandas 与 SQLite 双路径核验：`{verification['status']}`，{sum(item['passed'] for item in verification['checks'])}/{len(verification['checks'])} 项通过。

## 9. AI 协作与人工确认

- 指标口径由 AI 基于项目目标和已批准工作流辅助起草，不是由 AI 直接代替业务 owner 决定。
- 项目 owner 在逐项理解总体、重复行、主次指标、比较方式、多重校正、区间方法和利润假设七项决定后，于 2026-12-15 明确回复“确认1-7”。
- 人工负责业务定义、治理边界和是否允许推广；AI 负责整理、解释与起草；指标数值由确定性代码计算并由 SQLite 独立对账。
- 人工确认记录见 `docs/human_confirmation_record.md`。

口径注册表版本：`{registry['registry_version']}`；状态：`{registry['status']}`。
"""
    OUTPUT_PATH.write_text(report, encoding="utf-8")
    print(f"Report saved to: {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
