"""Run experiment-validity checks and frozen-metric analysis for Hillstrom."""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2, chi2_contingency, norm, ttest_ind

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.constants import PRE_TREATMENT_FEATURES, TREATMENT_COLUMN  # noqa: E402

DATA_PATH = PROJECT_ROOT / "data" / "processed" / "hillstrom.parquet"
REGISTRY_PATH = PROJECT_ROOT / "config" / "metric_registry.json"
OUTPUT_PATH = PROJECT_ROOT / "artifacts" / "experiment_facts.json"
ARM_ORDER = ["No E-Mail", "Mens E-Mail", "Womens E-Mail"]
EMAIL_ARMS = ["Mens E-Mail", "Womens E-Mail"]


def proportion_difference(
    x_t: int,
    n_t: int,
    x_c: int,
    n_c: int,
    alpha: float = 0.05,
) -> dict:
    p_t = x_t / n_t
    p_c = x_c / n_c
    diff = p_t - p_c
    se = math.sqrt(p_t * (1 - p_t) / n_t + p_c * (1 - p_c) / n_c)
    z_value = norm.ppf(1 - alpha / 2)
    pooled = (x_t + x_c) / (n_t + n_c)
    pooled_se = math.sqrt(pooled * (1 - pooled) * (1 / n_t + 1 / n_c))
    z_stat = diff / pooled_se if pooled_se > 0 else np.nan
    p_value = float(2 * norm.sf(abs(z_stat))) if pooled_se > 0 else np.nan
    return {
        "rate_treatment": float(p_t),
        "rate_control": float(p_c),
        "absolute_lift": float(diff),
        "relative_lift": float(diff / p_c) if p_c > 0 else None,
        "ci_low": float(diff - z_value * se),
        "ci_high": float(diff + z_value * se),
        "z_stat": float(z_stat),
        "p_value_uncorrected": p_value,
    }


def holm_adjust(p_values: list[float]) -> list[float]:
    count = len(p_values)
    order = np.argsort(p_values)
    adjusted = np.empty(count, dtype=float)
    running_max = 0.0
    for rank, index in enumerate(order):
        candidate = (count - rank) * p_values[int(index)]
        running_max = max(running_max, candidate)
        adjusted[int(index)] = min(1.0, running_max)
    return [float(value) for value in adjusted]


def stratified_spend_bootstrap(
    df: pd.DataFrame,
    replicates: int = 5000,
    seed: int = 42,
    chunk_size: int = 250,
) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    boot_means: dict[str, np.ndarray] = {}
    for arm in ARM_ORDER:
        values = df.loc[df[TREATMENT_COLUMN] == arm, "spend"].to_numpy(dtype=np.float64)
        n = len(values)
        means = np.empty(replicates, dtype=np.float64)
        for start in range(0, replicates, chunk_size):
            end = min(start + chunk_size, replicates)
            indices = rng.integers(0, n, size=(end - start, n))
            means[start:end] = values[indices].mean(axis=1)
        boot_means[arm] = means
    return boot_means


def converter_aov_bootstrap(
    df: pd.DataFrame,
    replicates: int = 5000,
    seed: int = 142,
    chunk_size: int = 250,
) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    boot_means: dict[str, np.ndarray] = {}
    converter_spend = df.loc[df["conversion"] == 1]
    for arm in ARM_ORDER:
        values = converter_spend.loc[
            converter_spend[TREATMENT_COLUMN] == arm, "spend"
        ].to_numpy(dtype=np.float64)
        n = len(values)
        means = np.empty(replicates, dtype=np.float64)
        for start in range(0, replicates, chunk_size):
            end = min(start + chunk_size, replicates)
            indices = rng.integers(0, n, size=(end - start, n))
            means[start:end] = values[indices].mean(axis=1)
        boot_means[arm] = means
    return boot_means


def explain_smd(smd: float) -> str:
    absolute = abs(smd)
    if absolute < 0.05:
        return "negligible"
    if absolute < 0.10:
        return "small"
    return "imbalance_flag"


def balance_table(df: pd.DataFrame) -> tuple[list[dict], dict]:
    features: list[tuple[str, np.ndarray]] = []
    for column in ["recency", "history", "mens", "womens", "newbie"]:
        features.append((column, df[column].to_numpy(dtype=float)))
    for column in ["history_segment", "zip_code", "channel"]:
        dummies = pd.get_dummies(df[column], prefix=column, dtype=float)
        for name in dummies.columns:
            features.append((str(name), dummies[name].to_numpy(dtype=float)))

    rows: list[dict] = []
    control_mask = df[TREATMENT_COLUMN] == "No E-Mail"
    for arm in EMAIL_ARMS:
        arm_mask = df[TREATMENT_COLUMN] == arm
        for name, values in features:
            treated = values[arm_mask]
            control = values[control_mask]
            pooled_sd = math.sqrt(
                (treated.var(ddof=1) + control.var(ddof=1)) / 2
            )
            smd = (
                float((treated.mean() - control.mean()) / pooled_sd)
                if pooled_sd > 0
                else 0.0
            )
            rows.append(
                {
                    "treatment_arm": arm,
                    "feature": name,
                    "mean_treatment": float(treated.mean()),
                    "mean_control": float(control.mean()),
                    "smd": smd,
                    "absolute_smd": abs(smd),
                    "interpretation": explain_smd(smd),
                }
            )
    max_row = max(rows, key=lambda row: row["absolute_smd"])
    summary = {
        "comparisons": len(EMAIL_ARMS),
        "features_compared": len(features),
        "threshold": 0.10,
        "max_absolute_smd": max_row["absolute_smd"],
        "max_row": max_row,
        "flags_above_threshold": [
            row for row in rows if row["absolute_smd"] >= 0.10
        ],
        "passed": max_row["absolute_smd"] < 0.10,
    }
    return rows, summary


def arm_summaries(df: pd.DataFrame) -> list[dict]:
    output = []
    for arm in ARM_ORDER:
        part = df[df[TREATMENT_COLUMN] == arm]
        n = int(len(part))
        visits = int(part["visit"].sum())
        conversions = int(part["conversion"].sum())
        spend_total = float(part["spend"].sum())
        output.append(
            {
                "arm": arm,
                "customers": n,
                "visits": visits,
                "visit_rate": visits / n,
                "conversions": conversions,
                "conversion_rate": conversions / n,
                "spend_total": spend_total,
                "spend_per_customer": spend_total / n,
                "aov_among_converters": (
                    spend_total / conversions if conversions > 0 else None
                ),
            }
        )
    return output


def main() -> int:
    started = time.perf_counter()
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    if registry.get("status") != "METRICS_FROZEN":
        raise AssertionError("Metric registry is not frozen.")

    df = pd.read_parquet(DATA_PATH)
    if len(df) != 64000 or set(df[TREATMENT_COLUMN].astype(str)) != set(ARM_ORDER):
        raise AssertionError("Processed data does not satisfy the frozen experiment contract.")

    # Sample-ratio mismatch (SRM): equal random allocation is the design expectation.
    arm_counts = np.array(
        [int((df[TREATMENT_COLUMN] == arm).sum()) for arm in ARM_ORDER],
        dtype=float,
    )
    expected_counts = np.full(3, len(df) / 3)
    srm_stat = float(np.sum((arm_counts - expected_counts) ** 2 / expected_counts))
    srm_p_value = float(chi2.sf(srm_stat, df=2))

    # Outcome distributions also have an overall chi-square validity diagnostic.
    visit_table = pd.crosstab(df[TREATMENT_COLUMN], df["visit"]).reindex(ARM_ORDER)
    visit_chi2, visit_chi2_p, visit_dof, _ = chi2_contingency(visit_table)

    balance_rows, balance_summary = balance_table(df)
    summaries = arm_summaries(df)
    summary_by_arm = {row["arm"]: row for row in summaries}

    bootstrap_means = stratified_spend_bootstrap(
        df,
        replicates=int(registry["global_rules"]["bootstrap"]["replicates"]),
        seed=int(registry["global_rules"]["bootstrap"]["seed"]),
    )
    aov_bootstrap_means = converter_aov_bootstrap(
        df,
        replicates=int(registry["global_rules"]["bootstrap"]["replicates"]),
    )

    contrasts: list[dict] = []
    co_primary_indices: list[tuple[int, str]] = []
    visit_indices: list[int] = []
    for arm in EMAIL_ARMS:
        treatment = summary_by_arm[arm]
        control = summary_by_arm["No E-Mail"]
        visit = proportion_difference(
            treatment["visits"],
            treatment["customers"],
            control["visits"],
            control["customers"],
        )
        conversion = proportion_difference(
            treatment["conversions"],
            treatment["customers"],
            control["conversions"],
            control["customers"],
        )
        spend_diff = (
            treatment["spend_per_customer"] - control["spend_per_customer"]
        )
        treatment_spend = df.loc[
            df[TREATMENT_COLUMN] == arm, "spend"
        ].to_numpy(dtype=float)
        control_spend = df.loc[
            df[TREATMENT_COLUMN] == "No E-Mail", "spend"
        ].to_numpy(dtype=float)
        spend_test = ttest_ind(
            treatment_spend,
            control_spend,
            equal_var=False,
            alternative="two-sided",
        )
        spend_boot_diff = bootstrap_means[arm] - bootstrap_means["No E-Mail"]
        spend = {
            "rate_treatment": treatment["spend_per_customer"],
            "rate_control": control["spend_per_customer"],
            "absolute_lift": float(spend_diff),
            "relative_lift": (
                float(spend_diff / control["spend_per_customer"])
                if control["spend_per_customer"] > 0
                else None
            ),
            "ci_low": float(np.quantile(spend_boot_diff, 0.025)),
            "ci_high": float(np.quantile(spend_boot_diff, 0.975)),
            "welch_t_stat": float(spend_test.statistic),
            "p_value_uncorrected": float(spend_test.pvalue),
        }
        row = {
            "arm": arm,
            "comparator": "No E-Mail",
            "visit": visit,
            "conversion": conversion,
            "spend_per_customer": spend,
        }
        contrasts.append(row)
        visit_indices.append(len(contrasts) - 1)
        co_primary_indices.append((len(contrasts) - 1, "conversion"))
        co_primary_indices.append((len(contrasts) - 1, "spend_per_customer"))

    mens = summary_by_arm["Mens E-Mail"]
    womens = summary_by_arm["Womens E-Mail"]
    head_to_head = {
        "arm": "Mens E-Mail",
        "comparator": "Womens E-Mail",
        "visit": proportion_difference(
            mens["visits"],
            mens["customers"],
            womens["visits"],
            womens["customers"],
        ),
        "conversion": proportion_difference(
            mens["conversions"],
            mens["customers"],
            womens["conversions"],
            womens["customers"],
        ),
        "spend_per_customer": {
            "rate_treatment": mens["spend_per_customer"],
            "rate_control": womens["spend_per_customer"],
            "absolute_lift": float(
                mens["spend_per_customer"] - womens["spend_per_customer"]
            ),
            "relative_lift": float(
                (mens["spend_per_customer"] - womens["spend_per_customer"])
                / womens["spend_per_customer"]
            ),
            "ci_low": float(
                np.quantile(
                    bootstrap_means["Mens E-Mail"] - bootstrap_means["Womens E-Mail"],
                    0.025,
                )
            ),
            "ci_high": float(
                np.quantile(
                    bootstrap_means["Mens E-Mail"] - bootstrap_means["Womens E-Mail"],
                    0.975,
                )
            ),
            "welch_t_stat": float(
                ttest_ind(
                    df.loc[df[TREATMENT_COLUMN] == "Mens E-Mail", "spend"],
                    df.loc[df[TREATMENT_COLUMN] == "Womens E-Mail", "spend"],
                    equal_var=False,
                    alternative="two-sided",
                ).statistic
            ),
            "p_value_uncorrected": float(
                ttest_ind(
                    df.loc[df[TREATMENT_COLUMN] == "Mens E-Mail", "spend"],
                    df.loc[df[TREATMENT_COLUMN] == "Womens E-Mail", "spend"],
                    equal_var=False,
                    alternative="two-sided",
                ).pvalue
            ),
        },
    }

    # Holm correction for the pre-specified co-primary family (4 contrasts).
    co_primary_p_values = [
        contrasts[contrast_index][metric]["p_value_uncorrected"]
        for contrast_index, metric in co_primary_indices
    ]
    co_primary_adjusted = holm_adjust(co_primary_p_values)
    for (contrast_index, metric), adjusted in zip(
        co_primary_indices, co_primary_adjusted
    ):
        contrasts[contrast_index][metric]["p_value_holm"] = adjusted
        contrasts[contrast_index][metric]["significant_fwer_0_05"] = adjusted < 0.05

    head_to_head_p_values = [
        head_to_head["conversion"]["p_value_uncorrected"],
        head_to_head["spend_per_customer"]["p_value_uncorrected"],
    ]
    head_to_head_adjusted = holm_adjust(head_to_head_p_values)
    for metric, adjusted in zip(
        ["conversion", "spend_per_customer"], head_to_head_adjusted
    ):
        head_to_head[metric]["p_value_holm"] = adjusted
        head_to_head[metric]["significant_fwer_0_05"] = adjusted < 0.05

    # Separate pre-specified family for the upper-funnel process metric.
    visit_p_values = [
        contrasts[index]["visit"]["p_value_uncorrected"] for index in visit_indices
    ] + [head_to_head["visit"]["p_value_uncorrected"]]
    visit_adjusted = holm_adjust(visit_p_values)
    for index, adjusted in zip(visit_indices, visit_adjusted[:-1]):
        contrasts[index]["visit"]["p_value_holm"] = adjusted
        contrasts[index]["visit"]["significant_fwer_0_05"] = adjusted < 0.05
    head_to_head["visit"]["p_value_holm"] = visit_adjusted[-1]
    head_to_head["visit"]["significant_fwer_0_05"] = visit_adjusted[-1] < 0.05

    # Exact reconciliation identities.
    reconciliation = {
        "arm_counts_sum": int(arm_counts.sum()),
        "row_count": int(len(df)),
        "count_reconciled": int(arm_counts.sum()) == len(df),
        "arm_spend_sum": float(sum(row["spend_total"] for row in summaries)),
        "total_spend": float(df["spend"].sum()),
        "spend_reconciled": math.isclose(
            sum(row["spend_total"] for row in summaries),
            float(df["spend"].sum()),
            rel_tol=0,
            abs_tol=1e-8,
        ),
    }
    if not reconciliation["count_reconciled"] or not reconciliation["spend_reconciled"]:
        raise AssertionError(f"Reconciliation failed: {reconciliation}")

    def aov_difference(treatment_arm: str, comparator_arm: str) -> dict:
        treatment_values = df.loc[
            (df[TREATMENT_COLUMN] == treatment_arm) & (df["conversion"] == 1),
            "spend",
        ].to_numpy(dtype=float)
        comparator_values = df.loc[
            (df[TREATMENT_COLUMN] == comparator_arm) & (df["conversion"] == 1),
            "spend",
        ].to_numpy(dtype=float)
        diff_test = ttest_ind(
            treatment_values,
            comparator_values,
            equal_var=False,
            alternative="two-sided",
        )
        boot_diff = (
            aov_bootstrap_means[treatment_arm]
            - aov_bootstrap_means[comparator_arm]
        )
        return {
            "treatment_arm": treatment_arm,
            "comparator_arm": comparator_arm,
            "aov_treatment": float(treatment_values.mean()),
            "aov_comparator": float(comparator_values.mean()),
            "difference": float(treatment_values.mean() - comparator_values.mean()),
            "ci_low": float(np.quantile(boot_diff, 0.025)),
            "ci_high": float(np.quantile(boot_diff, 0.975)),
            "welch_p_value": float(diff_test.pvalue),
            "treatment_converter_count": int(len(treatment_values)),
            "comparator_converter_count": int(len(comparator_values)),
        }

    control_summary = summary_by_arm["No E-Mail"]
    spend_decomposition = []
    for arm in EMAIL_ARMS:
        treatment_summary = summary_by_arm[arm]
        conversion_delta = (
            treatment_summary["conversion_rate"]
            - control_summary["conversion_rate"]
        )
        aov_delta = (
            treatment_summary["aov_among_converters"]
            - control_summary["aov_among_converters"]
        )
        volume_contribution = (
            conversion_delta * control_summary["aov_among_converters"]
        )
        aov_contribution = treatment_summary["conversion_rate"] * aov_delta
        total_difference = (
            treatment_summary["spend_per_customer"]
            - control_summary["spend_per_customer"]
        )
        spend_decomposition.append(
            {
                "arm": arm,
                "total_spend_per_customer_difference": float(total_difference),
                "conversion_volume_contribution": float(volume_contribution),
                "aov_contribution": float(aov_contribution),
                "conversion_volume_share": (
                    float(volume_contribution / total_difference)
                    if total_difference != 0
                    else None
                ),
                "aov_share": (
                    float(aov_contribution / total_difference)
                    if total_difference != 0
                    else None
                ),
                "reconciles": math.isclose(
                    volume_contribution + aov_contribution,
                    total_difference,
                    rel_tol=0,
                    abs_tol=1e-12,
                ),
            }
        )

    post_hoc_diagnostics = {
        "purpose": "Post-hoc explanation of the already-frozen spend metric; does not change the primary outcomes.",
        "spend_decomposition_vs_control": spend_decomposition,
        "aov_differences": [
            aov_difference("Mens E-Mail", "No E-Mail"),
            aov_difference("Womens E-Mail", "No E-Mail"),
            aov_difference("Mens E-Mail", "Womens E-Mail"),
        ],
    }

    experiment_validity = {
        "srm": {
            "expected_equal_share": 1 / 3,
            "observed_counts": {
                arm: int(count) for arm, count in zip(ARM_ORDER, arm_counts)
            },
            "chi_square_statistic": srm_stat,
            "degrees_of_freedom": 2,
            "p_value": srm_p_value,
            "passed_alpha_0_05": srm_p_value >= 0.05,
        },
        "pre_treatment_balance": balance_summary,
        "visit_outcome_chi_square": {
            "statistic": float(visit_chi2),
            "p_value": float(visit_chi2_p),
            "degrees_of_freedom": int(visit_dof),
        },
        "reconciliation": reconciliation,
    }

    output = {
        "status": "ANALYZED",
        "registry_version": registry["registry_version"],
        "dataset_rows": int(len(df)),
        "arm_order": ARM_ORDER,
        "arm_summaries": summaries,
        "contrasts_vs_control": contrasts,
        "head_to_head_mens_vs_womens": head_to_head,
        "post_hoc_diagnostics": post_hoc_diagnostics,
        "experiment_validity": experiment_validity,
        "balance_rows": balance_rows,
        "method_notes": [
            "All randomized rows are retained; identical rows are not deduplicated because there is no customer ID.",
            "Co-primary family is conversion_rate and spend_per_customer across two email contrasts, Holm-adjusted at alpha 0.05.",
            "A separate two-test Holm family assesses conversion_rate and spend_per_customer for Mens E-Mail vs Womens E-Mail.",
            "The visit family contains three Holm-adjusted contrasts: two email-vs-control and Mens vs Womens.",
            "Spend confidence intervals use 5,000 stratified percentile bootstrap resamples with seed 42.",
            "Spend p-values use Welch two-sample t-tests; this does not assume equal variances.",
            "AOV among converters is diagnostic and receives no significance claim.",
            "Spend decomposition and AOV comparisons are post-hoc diagnostics; the frozen primary outcomes are unchanged.",
        ],
        "runtime_seconds": round(time.perf_counter() - started, 4),
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Status: {output['status']}")
    print(f"SRM p-value: {srm_p_value:.4f}; pass={srm_p_value >= 0.05}")
    print(
        "Max absolute pre-treatment SMD: "
        f"{balance_summary['max_absolute_smd']:.4f}; "
        f"pass={balance_summary['passed']}"
    )
    for item in contrasts:
        print(
            f"{item['arm']} vs control: "
            f"visit {item['visit']['absolute_lift']:+.4f}, "
            f"conversion {item['conversion']['absolute_lift']:+.4f} "
            f"(Holm p={item['conversion']['p_value_holm']:.3g}), "
            f"spend/customer {item['spend_per_customer']['absolute_lift']:+.4f} "
            f"(Holm p={item['spend_per_customer']['p_value_holm']:.3g})"
        )
    print(
        "Mens vs Womens: "
        f"visit {head_to_head['visit']['absolute_lift']:+.4f}, "
        f"conversion {head_to_head['conversion']['absolute_lift']:+.4f} "
        f"(Holm p={head_to_head['conversion']['p_value_holm']:.3g}), "
        f"spend/customer {head_to_head['spend_per_customer']['absolute_lift']:+.4f} "
        f"(Holm p={head_to_head['spend_per_customer']['p_value_holm']:.3g})"
    )
    print(f"Facts saved to: {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
