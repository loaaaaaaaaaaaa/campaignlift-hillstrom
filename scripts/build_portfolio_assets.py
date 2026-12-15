"""Build portfolio figures, case-study narrative, and grounded resume bullets."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = PROJECT_ROOT / "artifacts"
FIGURES = ARTIFACTS / "figures"
DOCS = PROJECT_ROOT / "docs"

NAVY = "#173F5F"
TEAL = "#0D7C73"
AMBER = "#D98A2B"
GREY = "#8B97A8"
INK = "#17212B"
MUTED = "#637083"
RED = "#C94B4B"


def load_json(name: str) -> dict:
    return json.loads((ARTIFACTS / name).read_text(encoding="utf-8"))


def style_axes(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#C9D0D8")
    ax.spines["bottom"].set_color("#C9D0D8")
    ax.grid(axis=grid_axis, color="#E7EAEE", linewidth=0.9)
    ax.set_axisbelow(True)
    ax.tick_params(colors="#465264", labelsize=9)


def save_figure(fig: plt.Figure, filename: str) -> None:
    fig.savefig(FIGURES / filename, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def build_experiment_validity(experiment: dict) -> None:
    validity = experiment["experiment_validity"]
    arms = ["No E-Mail", "Mens E-Mail", "Womens E-Mail"]
    counts = [validity["srm"]["observed_counts"][arm] for arm in arms]
    expected = 64000 / 3

    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.8), gridspec_kw={"width_ratios": [0.9, 1.25]})
    colors = [GREY, TEAL, AMBER]
    bars = axes[0].bar(arms, counts, color=colors, width=0.68)
    axes[0].axhline(expected, color=NAVY, linestyle="--", linewidth=1.6, label="Expected equal arm")
    axes[0].set_ylim(21000, 21550)
    axes[0].set_ylabel("Customers")
    axes[0].set_title("Sample-ratio check", loc="left", fontweight="bold", color=INK)
    axes[0].tick_params(axis="x", rotation=12)
    axes[0].legend(frameon=False, fontsize=8)
    for bar, value in zip(bars, counts):
        axes[0].text(
            bar.get_x() + bar.get_width() / 2,
            value + 28,
            f"{value:,}",
            ha="center",
            fontsize=9,
            color=INK,
            fontweight="bold",
        )
    axes[0].text(
        0.99,
        0.04,
        f"SRM p = {validity['srm']['p_value']:.4f}",
        transform=axes[0].transAxes,
        ha="right",
        fontsize=9,
        color=TEAL,
        fontweight="bold",
    )
    style_axes(axes[0])

    balance = pd.DataFrame(experiment["balance_rows"]).sort_values(
        "absolute_smd", ascending=False
    ).head(12)
    labels = (
        balance["feature"].str.replace("history_segment_", "history: ", regex=False)
        .str.replace("zip_code_", "zip: ", regex=False)
    )
    balance_colors = [TEAL if arm == "Mens E-Mail" else AMBER for arm in balance["treatment_arm"]]
    axes[1].barh(labels, balance["absolute_smd"], color=balance_colors, height=0.68)
    axes[1].axvline(0.10, color=RED, linestyle="--", linewidth=1.5)
    axes[1].text(0.102, len(balance) - 2.6, "0.10 threshold", color=RED, fontsize=8)
    axes[1].set_xlim(0, 0.115)
    axes[1].set_xlabel("Absolute standardized mean difference")
    axes[1].set_title("Largest pre-treatment imbalances", loc="left", fontweight="bold", color=INK)
    axes[1].invert_yaxis()
    style_axes(axes[1], grid_axis="x")

    fig.suptitle(
        "Randomization passed before outcome analysis",
        x=0.02,
        ha="left",
        fontsize=15,
        fontweight="bold",
        color=INK,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    save_figure(fig, "01_experiment_validity.png")


def build_incremental_effects(experiment: dict) -> None:
    contrasts = experiment["contrasts_vs_control"]
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.8))
    for ax, metric, title, multiplier, unit in [
        (
            axes[0],
            "conversion",
            "Incremental conversion rate",
            100,
            "percentage points",
        ),
        (
            axes[1],
            "spend_per_customer",
            "Incremental spend per customer",
            1,
            "USD",
        ),
    ]:
        labels = [row["arm"].replace(" E-Mail", "") for row in contrasts]
        values = np.array([row[metric]["absolute_lift"] * multiplier for row in contrasts])
        low = np.array(
            [
                (row[metric]["absolute_lift"] - row[metric]["ci_low"]) * multiplier
                for row in contrasts
            ]
        )
        high = np.array(
            [
                (row[metric]["ci_high"] - row[metric]["absolute_lift"]) * multiplier
                for row in contrasts
            ]
        )
        ax.bar(
            labels,
            values,
            color=[TEAL, AMBER],
            width=0.58,
            yerr=np.vstack([low, high]),
            capsize=5,
            error_kw={"ecolor": NAVY, "elinewidth": 1.5, "capthick": 1.5},
        )
        ax.axhline(0, color="#7B8798", linewidth=1)
        for index, value in enumerate(values):
            label = f"+{value:.2f}" if unit == "percentage points" else f"+${value:.2f}"
            ax.text(
                index,
                value + (high[index] if high[index] > 0 else 0) + (0.08 if multiplier == 1 else 0.0005),
                label,
                ha="center",
                va="bottom",
                fontsize=10,
                fontweight="bold",
                color=INK,
            )
        ax.set_ylabel(unit)
        ax.set_title(title, loc="left", fontweight="bold", color=INK)
        ax.set_ylim(0, max(values + high) * 1.28)
        style_axes(ax)
    fig.suptitle(
        "Both emails create positive lift versus No E-Mail",
        x=0.02,
        ha="left",
        fontsize=15,
        fontweight="bold",
        color=INK,
    )
    fig.text(
        0.02,
        0.91,
        "Bars show absolute lift; whiskers show 95% confidence intervals.",
        fontsize=9,
        color=MUTED,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.87])
    save_figure(fig, "02_incremental_effects.png")


def build_head_to_head(experiment: dict) -> None:
    head = experiment["head_to_head_mens_vs_womens"]
    specs = [
        ("visit", "Visit rate", 100, "pp"),
        ("conversion", "Conversion rate", 100, "pp"),
        ("spend_per_customer", "Spend / customer", 1, "USD"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(12.4, 3.9))
    for ax, (metric, title, multiplier, unit) in zip(axes, specs):
        item = head[metric]
        estimate = item["absolute_lift"] * multiplier
        low = item["ci_low"] * multiplier
        high = item["ci_high"] * multiplier
        ax.errorbar(
            [0],
            [estimate],
            yerr=[[estimate - low], [high - estimate]],
            fmt="o",
            markersize=10,
            color=TEAL,
            ecolor=NAVY,
            elinewidth=2.2,
            capsize=6,
        )
        ax.axhline(0, color="#8995A5", linestyle="--", linewidth=1.2)
        ax.set_xlim(-0.75, 0.75)
        ax.set_xticks([0])
        ax.set_xticklabels(["Mens - Womens"])
        ax.set_title(title, fontweight="bold", color=INK)
        ax.set_ylabel(unit)
        prefix = "$" if unit == "USD" else "+"
        suffix = "" if unit == "USD" else " pp"
        ax.text(
            0.04,
            0.06,
            f"{prefix}{estimate:.2f}{suffix}\n95% CI [{low:.2f}, {high:.2f}]",
            transform=ax.transAxes,
            fontsize=8.5,
            color=MUTED,
        )
        style_axes(ax)
    fig.suptitle(
        "Mens E-Mail outperforms Womens E-Mail on every measured funnel outcome",
        x=0.02,
        ha="left",
        fontsize=14.5,
        fontweight="bold",
        color=INK,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.89])
    save_figure(fig, "03_mens_vs_womens.png")


def build_policy_sensitivity(experiment: dict, policy: dict) -> None:
    scenario_df = pd.DataFrame(
        [
            {
                "margin": row["gross_margin"],
                "cost": row["email_cost"],
                "dr_profit": row["incremental_profit_per_customer"]["estimate"],
                "model_profit": row["direct_modeled_profit_gain_per_customer"],
            }
            for row in policy["scenario_grid"]
        ]
    )
    static = {row["policy"]: row for row in policy["static_policies_primary_case"]}

    def best_static(row: pd.Series) -> float:
        mens = (
            row["margin"]
            * static["always_mens_email"]["incremental_spend_per_customer"]
            - row["cost"]
        )
        womens = (
            row["margin"]
            * static["always_womens_email"]["incremental_spend_per_customer"]
            - row["cost"]
        )
        return max(0.0, mens, womens)

    scenario_df["best_static"] = scenario_df.apply(best_static, axis=1)
    scenario_df["delta"] = scenario_df["dr_profit"] - scenario_df["best_static"]
    matrix_profit = scenario_df.pivot(index="margin", columns="cost", values="dr_profit")
    matrix_delta = scenario_df.pivot(index="margin", columns="cost", values="delta")

    custom_cmap = LinearSegmentedColormap.from_list(
        "profit", ["#C94B4B", "#F4F1EA", "#16836E"]
    )
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.2))
    for ax, matrix, title, vmin, vmax in [
        (
            axes[0],
            matrix_profit,
            "Personalized DR incremental profit",
            min(-0.10, matrix_profit.min().min()),
            max(0.18, matrix_profit.max().max()),
        ),
        (
            axes[1],
            matrix_delta,
            "Personalized DR minus best static policy",
            -0.12,
            0.06,
        ),
    ]:
        image = ax.imshow(matrix.values, cmap=custom_cmap, vmin=vmin, vmax=vmax, aspect="auto")
        ax.set_xticks(range(len(matrix.columns)))
        ax.set_xticklabels([f"${value:.2f}" for value in matrix.columns])
        ax.set_yticks(range(len(matrix.index)))
        ax.set_yticklabels([f"{value:.0%}" for value in matrix.index])
        ax.set_xlabel("Email cost")
        ax.set_ylabel("Gross margin")
        ax.set_title(title, loc="left", fontweight="bold", color=INK)
        for row_index in range(matrix.shape[0]):
            for col_index in range(matrix.shape[1]):
                value = matrix.values[row_index, col_index]
                text_color = "white" if value < vmin + 0.36 * (vmax - vmin) else INK
                ax.text(
                    col_index,
                    row_index,
                    f"{value:+.3f}",
                    ha="center",
                    va="center",
                    fontsize=9,
                    color=text_color,
                    fontweight="bold",
                )
        ax.tick_params(length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
        fig.colorbar(image, ax=ax, fraction=0.046, pad=0.05)
    fig.suptitle(
        "The personalized policy does not reliably beat the best static benchmark",
        x=0.02,
        ha="left",
        fontsize=14.5,
        fontweight="bold",
        color=INK,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.9])
    save_figure(fig, "04_policy_sensitivity.png")


def build_policy_primary(experiment: dict, policy: dict) -> None:
    primary = policy["primary_illustrative_case"]
    static = {row["policy"]: row for row in policy["static_policies_primary_case"]}
    labels = ["No email", "All Mens", "All Womens", "Personalized\n(DR estimate)", "Personalized\n(model only)"]
    profits = [
        0.0,
        static["always_mens_email"]["incremental_profit_per_customer"],
        static["always_womens_email"]["incremental_profit_per_customer"],
        primary["incremental_profit_per_customer"]["estimate"],
        primary["direct_modeled_profit_gain_per_customer"],
    ]
    colors = [GREY, TEAL, AMBER, NAVY, "#B8C2CE"]
    fig, ax = plt.subplots(figsize=(10.2, 4.6))
    bars = ax.bar(labels, profits, color=colors, width=0.66)
    bars[3].set_hatch("//")
    low = primary["incremental_profit_per_customer"]["ci_low"]
    high = primary["incremental_profit_per_customer"]["ci_high"]
    ax.errorbar(
        [3],
        [profits[3]],
        yerr=[[profits[3] - low], [high - profits[3]]],
        fmt="none",
        ecolor=INK,
        elinewidth=1.8,
        capsize=6,
    )
    ax.axhline(0, color="#596779", linewidth=1.1)
    for bar, value in zip(bars, profits):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            value + (0.025 if value >= 0 else -0.07),
            f"${value:.3f}",
            ha="center",
            va="bottom" if value >= 0 else "top",
            fontsize=9.5,
            fontweight="bold",
            color=INK,
        )
    ax.annotate(
        f"DR 95% CI: [${low:.3f}, ${high:.3f}]",
        xy=(3, high),
        xytext=(3.35, high + 0.02),
        arrowprops={"arrowstyle": "->", "color": INK},
        fontsize=9,
        color=INK,
        ha="left",
    )
    ax.set_ylabel("Incremental profit per customer (USD)")
    ax.set_title(
        "Illustrative case: 40% gross margin and $0.10 email cost",
        loc="left",
        pad=28,
        fontweight="bold",
        color=INK,
    )
    ax.text(
        0,
        1.01,
        "Costs and margin are assumptions, not observed Hillstrom fields.",
        transform=ax.transAxes,
        fontsize=8.5,
        color=MUTED,
    )
    ax.set_ylim(min(low, -0.05) * 1.15, max(high, max(profits)) * 1.18)
    style_axes(ax)
    fig.tight_layout()
    save_figure(fig, "05_policy_comparison.png")


def build_documents(experiment: dict, policy: dict, verification: dict) -> None:
    mens = next(row for row in experiment["contrasts_vs_control"] if row["arm"] == "Mens E-Mail")
    womens = next(row for row in experiment["contrasts_vs_control"] if row["arm"] == "Womens E-Mail")
    head = experiment["head_to_head_mens_vs_womens"]
    validity = experiment["experiment_validity"]
    primary = policy["primary_illustrative_case"]
    static = {row["policy"]: row for row in policy["static_policies_primary_case"]}
    decomposition = {
        row["arm"]: row
        for row in experiment["post_hoc_diagnostics"][
            "spend_decomposition_vs_control"
        ]
    }
    qini = {
        (row["arm"], row["outcome"]): row["qini_normalized"]
        for row in policy["qini_test"]
    }
    mde = policy["primary_policy_diagnostics"]
    conversion_selection = policy["selection_notes"]["conversion"]
    conversion_selection_label = (
        " / ".join(conversion_selection["tied_winners"]) + "（验证集打平）"
        if not conversion_selection["unique_winner"]
        else policy["selected_candidates"]["conversion"]
    )
    mens_test_spend_lift = static["always_mens_email"][
        "incremental_spend_per_customer"
    ]

    story = f"""# CampaignLift / Hillstrom 分析说明

## 项目目标

项目比较男装主题邮件、女装主题邮件和不发送邮件对客户访问、购买与消费金额的影响，并评估个性化 Uplift 策略是否优于统一发送策略。

## 当前结论与动作

- 男装和女装邮件相对不发送均带来正向增量，男装邮件的平均增量更高。
- 当前静态基准选择男装邮件；“全量男装”是继续验证的参照，不代表已经完成真实成本下的上线审批。
- 当前 T-learner 只是探索性模型。个性化策略没有可靠超过全量男装，因此不进入推广。

## 数据与方法

1. **数据质量**：数据包含 64,000 行、12 列。检查字段、缺失、取值范围、结果一致性、人数与金额守恒。数据没有客户 ID，因此保留精确重复记录。
2. **实验可信度**：对三臂样本比例做 SRM 卡方检验，并比较 18 个实验前数值和类别水平；最大绝对 SMD 为 {validity['pre_treatment_balance']['max_absolute_smd']:.4f}。
3. **指标口径**：AI 辅助起草候选口径，项目 owner 确认总体、重复行、主次指标、比较方式、多重校正、区间方法和利润假设后冻结。购买转化率与人均消费为联合主指标，访问率为过程指标，转化者客单价仅作诊断。
4. **探索性 Uplift 模型**：仅使用 8 个实验前特征，按 60% / 20% / 20% 分层拆分。验证集评估候选模型，测试集独立评估，并用 DR 方法估计策略相对不发送的增量价值。
5. **结果核验**：指标与守恒关系通过 Pandas 和 SQLite 双路径对账。个性化策略未稳定优于静态基准时，不形成推广建议。

## 主要结果

1. 男装邮件相对不发送，购买转化率提高 **{mens['conversion']['absolute_lift']*100:.2f} 个百分点**（Holm p = {mens['conversion']['p_value_holm']:.2e}），人均消费增加 **${mens['spend_per_customer']['absolute_lift']:.2f}**。
2. 女装邮件相对不发送也有正向效果。男装相对女装，转化率高 **{head['conversion']['absolute_lift']*100:.2f} 个百分点**（Holm p = {head['conversion']['p_value_holm']:.4f}），人均消费高 **${head['spend_per_customer']['absolute_lift']:.2f}**（Holm p = {head['spend_per_customer']['p_value_holm']:.4f}）。
3. 男装相对不发送的人均消费增量为 **${mens['spend_per_customer']['absolute_lift']:.2f}**。事后分解显示，其中 **{decomposition['Mens E-Mail']['conversion_volume_share']*100:.1f}%** 来自购买人数增加；转化者客单价差异很小。该分解不改变已冻结的主指标。
4. 在毛利率 40%、邮件成本 $0.10 的假设情景中，个性化策略 DR 增量为 **${primary['incremental_profit_per_customer']['estimate']:.4f}/客户**，95% 区间为 **[{'−' if primary['incremental_profit_per_customer']['ci_low'] < 0 else ''}${abs(primary['incremental_profit_per_customer']['ci_low']):.4f}, ${primary['incremental_profit_per_customer']['ci_high']:.4f}]**；全量男装为 **${static['always_mens_email']['incremental_profit_per_customer']:.4f}/客户**。个性化推广门禁为 `{verification['personalization_superiority_gate']['passed']}`。

## 模型诊断与数字对账

- 转化模型的验证选择为：{conversion_selection_label}。两个候选模型的策略增益和平均归一化 Qini 相同，没有形成唯一有效的模型选择；测试评估使用 `{policy['evaluation_candidates']['conversion']}` 作为确定性回退。
- 测试集归一化 Qini 中，男装消费为 {qini[('Mens E-Mail', 'spend')]:.3f}、男装转化为 {qini[('Mens E-Mail', 'conversion')]:.3f}、女装转化为 {qini[('Womens E-Mail', 'conversion')]:.3f}。负 Qini 表示当前模型在这些分组的增量排序没有优于随机基准。
- 当前 DR 区间的近似 80% 功效 MDE 为每客户 ${mde['approximate_mde_80_power']:.3f}，90% 功效约为 ${mde['approximate_mde_90_power']:.3f}。结果只能说明当前模型和测试样本不足以证明个性化优于静态策略，不能证明个性化空间不存在。
- 全样本男装消费增量为 ${mens['spend_per_customer']['absolute_lift']:.3f}，20% 测试集随机组均值为 ${mens_test_spend_lift:.3f}。测试估计落在全样本 95% 区间内，差异与抽样波动一致，不是挑选有利样本。

## 人工与 AI 分工

- **项目 owner**：确认分析总体、重复行处理、主次指标、比较方式、多重校正、区间方法和利润假设，并决定是否允许推广。
- **AI**：起草候选口径，解释统计后果，生成脚本、图表和说明文档初稿。
- **确定性代码**：完成数据校验、指标计算、置信区间、模型、策略模拟及 Pandas / SQLite 双路径核验。

完整口径确认记录见 [指标口径确认记录](human_confirmation_record.md)。

## 图 1：随机化与实验前平衡

![实验有效性](../artifacts/figures/01_experiment_validity.png)

## 图 2：邮件相对不发送的增量

![相对不发送的增量](../artifacts/figures/02_incremental_effects.png)

## 图 3：男装与女装头对头比较

![男装对比女装](../artifacts/figures/03_mens_vs_womens.png)

## 图 4：成本与毛利敏感性

![成本毛利敏感性](../artifacts/figures/04_policy_sensitivity.png)

## 图 5：示例情景下的策略对比

![策略比较](../artifacts/figures/05_policy_comparison.png)
"""
    (DOCS / "portfolio_story.md").write_text(story, encoding="utf-8")


def main() -> int:
    FIGURES.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    experiment = load_json("experiment_facts.json")
    policy = load_json("uplift_policy_facts.json")
    verification = load_json("verification_report.json")
    build_experiment_validity(experiment)
    build_incremental_effects(experiment)
    build_head_to_head(experiment)
    build_policy_sensitivity(experiment, policy)
    build_policy_primary(experiment, policy)
    build_documents(experiment, policy, verification)
    print(f"Saved 5 figures to: {FIGURES}")
    print(f"Saved case study to: {DOCS / 'portfolio_story.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
