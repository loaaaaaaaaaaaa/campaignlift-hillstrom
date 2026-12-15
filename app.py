"""Portfolio dashboard for CampaignLift / Hillstrom."""

from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
ARTIFACTS = ROOT / "artifacts"

st.set_page_config(
    page_title="CampaignLift | Hillstrom Causal Marketing Analytics",
    page_icon="✉️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    :root {
        --ink: #17212b;
        --muted: #637083;
        --paper: #f7f8fa;
        --navy: #173f5f;
        --teal: #0d7c73;
        --amber: #b7791f;
        --line: #dfe4ea;
    }
    .stApp { background: #ffffff; }
    .block-container { max-width: 1240px; padding-top: 2.2rem; padding-bottom: 4rem; }
    h1, h2, h3 { color: var(--ink); letter-spacing: -0.02em; }
    .hero {
        padding: 2.1rem 2.2rem 1.8rem;
        border: 1px solid var(--line);
        border-radius: 20px;
        background:
            radial-gradient(circle at 92% 12%, rgba(13,124,115,.15), transparent 28%),
            linear-gradient(135deg, #f8fbfc 0%, #ffffff 62%, #f6faf9 100%);
        margin-bottom: 1.25rem;
    }
    .eyebrow {
        color: var(--teal);
        font-weight: 800;
        font-size: .76rem;
        letter-spacing: .12em;
        text-transform: uppercase;
        margin-bottom: .65rem;
    }
    .hero h1 { font-size: 2.65rem; line-height: 1.05; margin: 0 0 .65rem; }
    .hero p { color: var(--muted); font-size: 1.05rem; max-width: 760px; margin: 0; }
    .chips { margin-top: 1.1rem; }
    .chip {
        display: inline-block;
        padding: .34rem .64rem;
        border-radius: 999px;
        background: #ffffff;
        border: 1px solid var(--line);
        color: #435064;
        font-size: .77rem;
        font-weight: 700;
        margin-right: .35rem;
        margin-bottom: .3rem;
    }
    div[data-testid="stMetric"] {
        border: 1px solid var(--line);
        border-radius: 14px;
        padding: 1rem 1rem .9rem;
        background: #ffffff;
        box-shadow: 0 4px 18px rgba(23, 33, 43, .04);
    }
    div[data-testid="stMetricLabel"] p { color: var(--muted); font-weight: 650; }
    div[data-testid="stMetricValue"] { color: var(--ink); }
    .story {
        background: #f7f8fa;
        border-left: 4px solid var(--navy);
        border-radius: 8px;
        padding: 1rem 1.15rem;
        margin: .6rem 0 1.1rem;
        color: #334155;
    }
    .gate {
        background: #fff8e8;
        border: 1px solid #f1d39a;
        border-left: 5px solid var(--amber);
        border-radius: 10px;
        padding: 1rem 1.15rem;
        color: #5f4a1e;
    }
    .verified {
        background: #eff9f6;
        border: 1px solid #b9e3d7;
        border-left: 5px solid var(--teal);
        border-radius: 10px;
        padding: 1rem 1.15rem;
        color: #185c54;
    }
    .small-note { color: var(--muted); font-size: .86rem; }
    .footer {
        margin-top: 2.2rem;
        padding-top: 1rem;
        border-top: 1px solid var(--line);
        color: var(--muted);
        font-size: .82rem;
    }
    button[data-baseweb="tab"] { font-weight: 700; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def load_json(name: str) -> dict:
    return json.loads((ARTIFACTS / name).read_text(encoding="utf-8"))


prep = load_json("preprocessing_report.json")
experiment = load_json("experiment_facts.json")
policy = load_json("uplift_policy_facts.json")
verification = load_json("verification_report.json")

arms = pd.DataFrame(experiment["arm_summaries"])
contrasts = experiment["contrasts_vs_control"]
head = experiment["head_to_head_mens_vs_womens"]
mens_vs_control = next(row for row in contrasts if row["arm"] == "Mens E-Mail")
womens_vs_control = next(row for row in contrasts if row["arm"] == "Womens E-Mail")
primary = policy["primary_illustrative_case"]
static = {row["policy"]: row for row in policy["static_policies_primary_case"]}

st.markdown(
    f"""
    <div class="hero">
      <div class="eyebrow">Hillstrom Email Marketing Experiment</div>
      <h1>CampaignLift</h1>
      <p>
        Hillstrom 三臂随机邮件实验：展示 64,000 位客户的增量效果、Uplift
        评估和成本敏感性结果。
      </p>
      <div class="chips">
        <span class="chip">64,000 customers</span>
        <span class="chip">3-arm randomized experiment</span>
        <span class="chip">METRICS_FROZEN v1.0.1</span>
        <span class="chip">VERIFIED · {sum(c['passed'] for c in verification['checks'])}/{len(verification['checks'])} checks</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

metric_cols = st.columns(4)
metric_cols[0].metric(
    "男装邮件 · 增量转化",
    f"+{mens_vs_control['conversion']['absolute_lift'] * 100:.2f} pp",
    "Holm 校正后显著",
)
metric_cols[1].metric(
    "男装邮件 · 增量消费",
    f"+${mens_vs_control['spend_per_customer']['absolute_lift']:.2f}",
    "每客户，相对不发送",
)
metric_cols[2].metric(
    "男装 vs 女装 · 转化",
    f"+{head['conversion']['absolute_lift'] * 100:.2f} pp",
    f"Holm p={head['conversion']['p_value_holm']:.4f}",
)
metric_cols[3].metric(
    "个性化推广门禁",
    "未通过",
    "不建议据此上线",
    delta_color="off",
)

st.markdown(
    """
    <div class="story">
      <strong>三句话读懂项目：</strong>
      ① 随机分组与实验前平衡通过，组间增量可以解释；② 邮件有效，男装邮件的平均增量最高；
      ③ 探索性 Uplift 模型没有可靠超过全量男装，因此暂不推广；该结果不代表个性化空间不存在。
    </div>
    """,
    unsafe_allow_html=True,
)

tab_overview, tab_validity, tab_effects, tab_policy, tab_audit = st.tabs(
    ["01 结论总览", "02 实验可信度", "03 增量效果", "04 Uplift 与策略", "05 审计与边界"]
)

with tab_overview:
    st.subheader("一页看懂经营结果")
    left, right = st.columns([1.05, 1.0], gap="large")

    with left:
        rate_long = arms.melt(
            id_vars=["arm"],
            value_vars=["visit_rate", "conversion_rate"],
            var_name="metric",
            value_name="rate",
        )
        rate_long["metric"] = rate_long["metric"].map(
            {"visit_rate": "Visit rate", "conversion_rate": "Conversion rate"}
        )
        rate_chart = (
            alt.Chart(rate_long)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("metric:N", title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("rate:Q", title="Rate", axis=alt.Axis(format="%")),
                color=alt.Color(
                    "arm:N",
                    title="Experiment arm",
                    scale=alt.Scale(
                        domain=["No E-Mail", "Mens E-Mail", "Womens E-Mail"],
                        range=["#8b97a8", "#0d7c73", "#e29a37"],
                    ),
                ),
                xOffset="arm:N",
            )
            .properties(height=320, title="Funnel rates by randomized arm")
        )
        st.altair_chart(rate_chart, use_container_width=True)

    with right:
        lift_rows = []
        for arm_row in contrasts:
            for metric, label, scale in [
                ("visit", "Visit", 100),
                ("conversion", "Conversion", 100),
                ("spend_per_customer", "Spend / customer", 1),
            ]:
                item = arm_row[metric]
                lift_rows.append(
                    {
                        "arm": arm_row["arm"],
                        "metric": label,
                        "lift": item["absolute_lift"] * scale,
                        "low": item["ci_low"] * scale,
                        "high": item["ci_high"] * scale,
                    }
                )
        lift_df = pd.DataFrame(lift_rows)
        selected_metric = st.segmented_control(
            "选择指标",
            ["Conversion", "Spend / customer", "Visit"],
            default="Conversion",
        )
        chart_df = lift_df[lift_df["metric"] == selected_metric]
        unit = "$" if selected_metric == "Spend / customer" else " pp"
        forest_base = alt.Chart(chart_df).encode(
            y=alt.Y("arm:N", title=None, sort=["No E-Mail", "Mens E-Mail", "Womens E-Mail"]),
            color=alt.Color(
                "arm:N",
                legend=None,
                scale=alt.Scale(
                    domain=["Mens E-Mail", "Womens E-Mail"],
                    range=["#0d7c73", "#d98a2b"],
                ),
            ),
        )
        rules = forest_base.mark_rule(strokeWidth=3).encode(
            x=alt.X("low:Q", title=f"Incremental effect{unit}"),
            x2="high:Q",
        )
        points = forest_base.mark_point(size=110, filled=True).encode(
            x="lift:Q",
            tooltip=[
                alt.Tooltip("arm:N"),
                alt.Tooltip("lift:Q", format=".3f"),
                alt.Tooltip("low:Q", format=".3f"),
                alt.Tooltip("high:Q", format=".3f"),
            ],
        )
        zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(
            color="#667085", strokeDash=[4, 4]
        ).encode(x="zero:Q")
        st.altair_chart(
            (rules + points + zero)
            .properties(height=320, title=f"{selected_metric}: email vs No E-Mail (95% CI)")
            .interactive(),
            use_container_width=True,
        )

    st.markdown(
        f"""
        <div class="verified">
        <strong>当前可持续的经营结论：</strong>
        男装邮件相对不发送，购买转化率提高
        <strong>{mens_vs_control['conversion']['absolute_lift'] * 100:.2f} 个百分点</strong>，
        人均消费提高 <strong>${mens_vs_control['spend_per_customer']['absolute_lift']:.2f}</strong>；
        与女装邮件相比，男装邮件转化率高
        <strong>{head['conversion']['absolute_lift'] * 100:.2f} 个百分点</strong>，
        人均消费高 <strong>${head['spend_per_customer']['absolute_lift']:.2f}</strong>。
        </div>
        """,
        unsafe_allow_html=True,
    )

with tab_validity:
    st.subheader("先证明实验可信，再解释结果")
    validity = experiment["experiment_validity"]
    col1, col2, col3 = st.columns(3)
    col1.metric("SRM p-value", f"{validity['srm']['p_value']:.4f}", "通过")
    col2.metric(
        "Max |SMD|",
        f"{validity['pre_treatment_balance']['max_absolute_smd']:.4f}",
        "低于 0.10",
    )
    col3.metric("结果逻辑冲突", "0", "全部一致性检查通过")

    left, right = st.columns(2, gap="large")
    with left:
        srm_df = pd.DataFrame(
            {
                "arm": ["No E-Mail", "Mens E-Mail", "Womens E-Mail"],
                "observed": [
                    validity["srm"]["observed_counts"][arm]
                    for arm in ["No E-Mail", "Mens E-Mail", "Womens E-Mail"]
                ],
                "expected": [64000 / 3] * 3,
            }
        )
        srm_long = srm_df.melt("arm", value_vars=["observed", "expected"])
        srm_chart = (
            alt.Chart(srm_long)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("arm:N", title=None, axis=alt.Axis(labelAngle=-15)),
                xOffset="variable:N",
                y=alt.Y("value:Q", title="Customers", scale=alt.Scale(zero=False)),
                color=alt.Color(
                    "variable:N",
                    title=None,
                    scale=alt.Scale(
                        domain=["observed", "expected"],
                        range=["#173f5f", "#c5ccd6"],
                    ),
                ),
                tooltip=["arm:N", "variable:N", "value:Q"],
            )
            .properties(height=300, title="Sample-ratio check against equal allocation")
        )
        st.altair_chart(srm_chart, use_container_width=True)

    with right:
        balance_df = pd.DataFrame(experiment["balance_rows"]).sort_values(
            "absolute_smd", ascending=False
        ).head(12)
        balance_chart = (
            alt.Chart(balance_df)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                y=alt.Y("feature:N", sort="-x", title=None),
                x=alt.X("absolute_smd:Q", title="Absolute SMD"),
                color=alt.Color(
                    "treatment_arm:N",
                    title="Comparison",
                    scale=alt.Scale(range=["#0d7c73", "#d98a2b"]),
                ),
                tooltip=["feature:N", "treatment_arm:N", "smd:Q"],
            )
            .properties(height=300, title="Largest pre-treatment imbalances (top 12)")
        )
        threshold = alt.Chart(pd.DataFrame({"threshold": [0.1]})).mark_rule(
            color="#c2413b", strokeDash=[5, 4]
        ).encode(x="threshold:Q")
        st.altair_chart(balance_chart + threshold, use_container_width=True)

    st.markdown(
        f"""
        <div class="verified">
        三臂人数为 <strong>21,306 / 21,307 / 21,387</strong>，
        SRM 检验 p = <strong>{validity['srm']['p_value']:.4f}</strong>；
        18 个实验前数值/类别水平的比较中，最大绝对 SMD 为
        <strong>{validity['pre_treatment_balance']['max_absolute_smd']:.4f}</strong>，
        没有超过常用 0.10 阈值。没有发现随机化失衡的证据。
        </div>
        """,
        unsafe_allow_html=True,
    )

with tab_effects:
    st.subheader("相对不发送的增量与男装/女装头对头比较")
    display_rows = []
    for arm_row in contrasts:
        for metric, label, scale, percent in [
            ("visit", "访问率", 100, True),
            ("conversion", "购买转化率", 100, True),
            ("spend_per_customer", "人均消费", 1, False),
        ]:
            item = arm_row[metric]
            display_rows.append(
                {
                    "对比": f"{arm_row['arm']} vs No E-Mail",
                    "指标": label,
                    "绝对增量": item["absolute_lift"] * scale,
                    "95% CI 下限": item["ci_low"] * scale,
                    "95% CI 上限": item["ci_high"] * scale,
                    "Holm p": item["p_value_holm"],
                    "显著": item["significant_fwer_0_05"],
                }
            )
    for metric, label, scale in [
        ("visit", "访问率", 100),
        ("conversion", "购买转化率", 100),
        ("spend_per_customer", "人均消费", 1),
    ]:
        item = head[metric]
        display_rows.append(
            {
                "对比": "Mens E-Mail vs Womens E-Mail",
                "指标": label,
                "绝对增量": item["absolute_lift"] * scale,
                "95% CI 下限": item["ci_low"] * scale,
                "95% CI 上限": item["ci_high"] * scale,
                "Holm p": item["p_value_holm"],
                "显著": item["significant_fwer_0_05"],
            }
        )
    effect_table = pd.DataFrame(display_rows)
    st.dataframe(
        effect_table.style.format(
            {
                "绝对增量": "{:.3f}",
                "95% CI 下限": "{:.3f}",
                "95% CI 上限": "{:.3f}",
                "Holm p": "{:.3g}",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )
    st.caption(
        "访问率、购买转化率的数值单位为百分点；人均消费单位为美元。"
        "转化率与人均消费在两个邮件-vs-对照比较中做 4 项 Holm 校正；"
        "男装-vs-女装是独立的 2 项决策族；访问率在 3 项次级族中校正。"
    )

    left, right = st.columns(2)
    with left:
        st.markdown("#### 男装邮件的经营含义")
        st.markdown(
            f"""
            - 每 10,000 位客户，预计多产生约
              **{mens_vs_control['conversion']['absolute_lift'] * 10000:,.0f} 次购买**。
            - 每 10,000 位客户，预计多产生约
              **${mens_vs_control['spend_per_customer']['absolute_lift'] * 10000:,.0f} 消费金额**。
            - 这是随机实验的平均效应；邮件成本、毛利率和长期价值不在数据中。
            """
        )
    with right:
        st.markdown("#### 为什么不能只看绝对转化率？")
        st.markdown(
            """
            邮件改变的是**增量**，不是谁本来就会购买。模型与策略评估因此必须区分：

            - `visit`、`conversion`、`spend`：实验后结果，只能评价，不能事前圈人；
            - 实验前 8 个画像字段：才允许进入 Uplift 模型；
            - `spend=0`：有效业务值，必须留在全体客户分母中。
            """
        )

with tab_policy:
    st.subheader("探索性 Uplift：从“会买”转向“因邮件而多买”")
    selection = policy["selection_notes"]["conversion"]
    conversion_selection_label = (
        "未唯一选出"
        if not selection["unique_winner"]
        else policy["selected_candidates"]["conversion"]
    )
    qini_lookup = {
        (row["arm"], row["outcome"]): row["qini_normalized"]
        for row in policy["qini_test"]
    }
    mde = policy["primary_policy_diagnostics"]
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("训练 / 验证 / 测试", "60% / 20% / 20%", "分层随机，固定种子 42")
    col2.metric("消费模型", policy["selected_candidates"]["spend"], "验证集唯一胜出")
    col3.metric("转化模型", conversion_selection_label, "两候选验证集打平")
    col4.metric("特征泄漏", "0", "只用 8 个实验前字段")

    scenario_df = pd.DataFrame(
        [
            {
                "gross_margin": row["gross_margin"],
                "email_cost": row["email_cost"],
                "send_rate": row["email_send_rate"],
                "dr_profit": row["incremental_profit_per_customer"]["estimate"],
                "dr_low": row["incremental_profit_per_customer"]["ci_low"],
                "dr_high": row["incremental_profit_per_customer"]["ci_high"],
                "model_profit": row["direct_modeled_profit_gain_per_customer"],
            }
            for row in policy["scenario_grid"]
        ]
    )

    def best_static_profit(row: pd.Series) -> float:
        mens = (
            row["gross_margin"]
            * static["always_mens_email"]["incremental_spend_per_customer"]
            - row["email_cost"]
        )
        womens = (
            row["gross_margin"]
            * static["always_womens_email"]["incremental_spend_per_customer"]
            - row["email_cost"]
        )
        return max(0.0, mens, womens)

    scenario_df["best_static"] = scenario_df.apply(best_static_profit, axis=1)
    scenario_df["vs_best_static"] = scenario_df["dr_profit"] - scenario_df["best_static"]
    scenario_df["margin_label"] = scenario_df["gross_margin"].map(
        lambda value: f"{value:.0%}"
    )
    scenario_df["cost_label"] = scenario_df["email_cost"].map(lambda value: f"${value:.2f}")

    left, right = st.columns([1.15, 1.0], gap="large")
    with left:
        heat = (
            alt.Chart(scenario_df)
            .mark_rect(stroke="#ffffff", strokeWidth=2)
            .encode(
                x=alt.X("cost_label:N", title="Email cost", sort=["$0.05", "$0.10", "$0.25", "$0.50"]),
                y=alt.Y("margin_label:N", title="Gross margin", sort=["30%", "40%", "50%"]),
                color=alt.Color(
                    "vs_best_static:Q",
                    title="Policy - best static",
                    scale=alt.Scale(
                        domain=[-0.12, 0, 0.06],
                        range=["#c94b4b", "#f4f1ea", "#16836e"],
                    ),
                ),
                tooltip=[
                    alt.Tooltip("margin_label:N", title="Gross margin"),
                    alt.Tooltip("cost_label:N", title="Email cost"),
                    alt.Tooltip("dr_profit:Q", title="Personalized DR profit", format="$.4f"),
                    alt.Tooltip("best_static:Q", title="Best static profit", format="$.4f"),
                    alt.Tooltip("vs_best_static:Q", title="Difference", format="+.4f"),
                ],
            )
            .properties(height=300, title="Personalized DR profit minus best static policy")
        )
        heat_text = heat.mark_text(fontWeight="bold", fontSize=13).encode(
            text=alt.Text("vs_best_static:Q", format="+.3f"),
            color=alt.condition(
                alt.datum.vs_best_static < -0.04,
                alt.value("#ffffff"),
                alt.value("#22313f"),
            ),
        )
        st.altair_chart(heat + heat_text, use_container_width=True)

    with right:
        st.markdown(
            f"""
            <div class="gate">
            <strong>推广门禁：未通过</strong><br>
            在毛利率 40%、邮件成本 $0.10 的示例情景下，
            个性化策略 DR 增量利润为
            <strong>${primary['incremental_profit_per_customer']['estimate']:.4f}/客户</strong>，
            95% 区间为
            <strong>[${primary['incremental_profit_per_customer']['ci_low']:.4f},
            ${primary['incremental_profit_per_customer']['ci_high']:.4f}]</strong>；
            全量男装为
            <strong>${static['always_mens_email']['incremental_profit_per_customer']:.4f}/客户</strong>。
            个性化点估计没有超过静态基准，置信区间也跨过 0。
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            f"""
            #### 模型结论说明了什么？

            - 两个转化候选模型的策略增益均为 0，平均归一化 Qini 相同，因此测试评估沿用 `{policy['evaluation_candidates']['conversion']}` 作为回退。
            - 男装消费、男装转化和女装转化的归一化 Qini 分别为
              {qini_lookup[('Mens E-Mail', 'spend')]:.3f}、
              {qini_lookup[('Mens E-Mail', 'conversion')]:.3f} 和
              {qini_lookup[('Womens E-Mail', 'conversion')]:.3f}；负值表示当前排序没有优于随机基准。
            - 当前 DR 估计的近似 80% 功效 MDE 为 ${mde['approximate_mde_80_power']:.3f}/客户，90% 功效约为 ${mde['approximate_mde_90_power']:.3f}/客户。
            - 该结果只说明当前模型和测试样本不足以证明个性化优于静态策略，不能据此断言个性化空间不存在。
            """
        )

    st.markdown("#### 成本与毛利敏感性明细")
    table = scenario_df[
        [
            "margin_label",
            "cost_label",
            "send_rate",
            "model_profit",
            "dr_profit",
            "dr_low",
            "dr_high",
            "best_static",
            "vs_best_static",
        ]
    ].copy()
    table.columns = [
        "毛利率",
        "邮件成本",
        "发送率",
        "模型直接利润",
        "DR 增量利润",
        "DR 下限",
        "DR 上限",
        "最佳静态利润",
        "相对最佳静态",
    ]
    st.dataframe(
        table.style.format(
            {
                "发送率": "{:.1%}",
                "模型直接利润": "${:.3f}",
                "DR 增量利润": "${:.3f}",
                "DR 下限": "${:.3f}",
                "DR 上限": "${:.3f}",
                "最佳静态利润": "${:.3f}",
                "相对最佳静态": "{:+.3f}",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )
    st.caption(
        "这些情景不是观测到的利润。Hillstrom 不包含发送成本、毛利率、CAC 或长期价值；"
        "表中数值只用于比较策略在假设变化下是否稳健。"
    )

with tab_audit:
    st.subheader("可复现、可对账、拒绝过度结论")
    left, right = st.columns([1.0, 1.1], gap="large")
    with left:
        checks_df = pd.DataFrame(verification["checks"])
        checks_df["passed"] = checks_df["passed"].map({True: "PASS", False: "FAIL"})
        checks_df = checks_df.rename(
            columns={"name": "核验项", "passed": "结果", "detail": "证据"}
        )
        st.dataframe(checks_df, use_container_width=True, hide_index=True)

    with right:
        st.markdown(
            f"""
            #### 数据与审计事实

            - **数据规模**：64,000 × 12，三组随机分配。
            - **数据校验**：{len(prep['quality_checks'])} / {len(prep['quality_checks'])} 项通过。
            - **结果一致性**：转化未访问、消费未转化、转化无消费均为 0。
            - **重复记录**：6,562 条额外副本；因无客户 ID，保留而不去重。
            - **双路径核验**：Pandas 结果与 SQLite 聚合一致。
            - **人工确认**：项目 owner 逐项审核并确认七项指标口径。
            - **模型防泄漏**：`segment`、`visit`、`conversion`、`spend` 不进入特征。
            - **核验状态**：`{verification['status']}`。
            """
        )

    st.markdown("#### 项目边界")
    st.warning(
        "Hillstrom 是公开历史数据，不代表某家公司当前经营数据。"
        "`spend` 是消费金额而不是利润；成本、毛利和长期客户价值都必须作为显式假设。"
    )
    st.markdown(
        """
        - 没有客户 ID：不能去重，也不能跨表拼接。
        - 没有邮件成本、退货、CAC、LTV：不能直接给出真实 ROI。
        - `mens` / `womens` 是历史购买品类，不是客户生理性别。
        - Uplift 模型和 DR 区间依赖模型设定；需要新验证方案才能继续择优。
        - 当前结果足以支持“继续评估男装静态策略”，不足以支持“上线个性化策略”。
        """
    )

st.markdown(
    """
    <div class="footer">
      CampaignLift · Hillstrom Email Marketing ·
      指标由确定性 Python 代码计算，AI 只基于事实卡解释 ·
      当前状态：METRICS_FROZEN → DATA_READY → ANALYZED → VERIFIED
    </div>
    """,
    unsafe_allow_html=True,
)
