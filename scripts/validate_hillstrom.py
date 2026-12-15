"""Validate the Hillstrom dataset and profile the three randomized arms."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, norm

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.constants import EXPECTED_ROWS, REQUIRED_COLUMNS  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate Hillstrom data.")
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Path to Hillstrom CSV. Auto-detects the first CSV in data/raw if omitted.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "artifacts" / "hillstrom_profile.json",
    )
    return parser.parse_args()


def normalize_columns(columns: list[str]) -> tuple[pd.DataFrame, dict[str, str]]:
    mapping = {
        col: col.strip().lower().replace(" ", "_").replace("-", "_")
        for col in columns
    }
    return mapping


def proportion_diff_ci(
    x1: int,
    n1: int,
    x2: int,
    n2: int,
    alpha: float = 0.05,
) -> dict[str, float]:
    p1 = x1 / n1
    p2 = x2 / n2
    diff = p1 - p2
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    z = norm.ppf(1 - alpha / 2)
    z_stat = diff / se if se > 0 else np.nan
    p_value = 2 * (1 - norm.cdf(abs(z_stat))) if se > 0 else np.nan
    return {
        "rate_treatment": p1,
        "rate_control": p2,
        "absolute_lift": diff,
        "relative_lift": diff / p2 if p2 > 0 else np.nan,
        "ci_low": diff - z * se,
        "ci_high": diff + z * se,
        "z_stat": float(z_stat),
        "p_value": float(p_value),
    }


def main() -> int:
    args = parse_args()
    if args.input is None:
        candidates = sorted(
            list((PROJECT_ROOT / "data" / "raw").glob("*.csv"))
            + list((PROJECT_ROOT / "data" / "raw").glob("*.csv.gz"))
        )
        if not candidates:
            print(
                "No Hillstrom CSV or CSV.GZ found in data/raw/. "
                "Download the dataset and place it there.",
                file=sys.stderr,
            )
            return 1
        input_path = candidates[0]
    else:
        input_path = args.input

    try:
        df = pd.read_csv(input_path)
    except Exception as exc:
        print(f"Could not read {input_path}: {exc}", file=sys.stderr)
        return 1

    column_mapping = normalize_columns(list(df.columns))
    df = df.rename(columns=column_mapping)
    missing_columns = [col for col in REQUIRED_COLUMNS if col not in df.columns]

    if missing_columns:
        print(f"Missing required columns: {missing_columns}", file=sys.stderr)
        print(f"Actual columns: {list(df.columns)}")
        return 2

    for column in ["visit", "conversion", "mens", "womens", "newbie"]:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df["spend"] = pd.to_numeric(df["spend"], errors="coerce")
    df["history"] = pd.to_numeric(df["history"], errors="coerce")

    duplicate_rows = int(df.duplicated().sum())
    inconsistent = {
        "conversion_without_visit": int(
            ((df["conversion"] == 1) & (df["visit"] == 0)).sum()
        ),
        "spend_without_conversion": int(
            ((df["spend"] > 0) & (df["conversion"] == 0)).sum()
        ),
        "conversion_without_spend": int(
            ((df["conversion"] == 1) & (df["spend"] <= 0)).sum()
        ),
    }

    group_stats = (
        df.groupby("segment")
        .agg(
            customers=("segment", "size"),
            visits=("visit", "sum"),
            visit_rate=("visit", "mean"),
            conversions=("conversion", "sum"),
            conversion_rate=("conversion", "mean"),
            spend_total=("spend", "sum"),
            spend_per_customer=("spend", "mean"),
            history_mean=("history", "mean"),
            recency_mean=("recency", "mean"),
        )
        .reset_index()
    )
    group_stats["aov_among_converters"] = group_stats.apply(
        lambda row: row["spend_total"] / row["conversions"]
        if row["conversions"] > 0
        else np.nan,
        axis=1,
    )

    treatment_groups = [group for group in group_stats["segment"].unique() if group != "No E-Mail"]
    control = group_stats.loc[group_stats["segment"] == "No E-Mail"]
    control_row = control.iloc[0] if len(control) else None

    arm_lifts: dict[str, dict[str, float]] = {}
    if control_row is not None:
        for treatment in treatment_groups:
            row = group_stats.loc[group_stats["segment"] == treatment].iloc[0]
            arm_lifts[str(treatment)] = {
                "visit": proportion_diff_ci(
                    int(row["visits"]),
                    int(row["customers"]),
                    int(control_row["visits"]),
                    int(control_row["customers"]),
                ),
                "conversion": proportion_diff_ci(
                    int(row["conversions"]),
                    int(row["customers"]),
                    int(control_row["conversions"]),
                    int(control_row["customers"]),
                ),
                "spend_per_customer_diff": float(
                    row["spend_per_customer"] - control_row["spend_per_customer"]
                ),
            }

    contingency = pd.crosstab(df["segment"], df["visit"])
    visit_chi2, visit_p, visit_dof, _ = chi2_contingency(contingency)

    report = {
        "file": str(input_path),
        "rows": int(len(df)),
        "expected_rows": EXPECTED_ROWS,
        "columns": list(df.columns),
        "missing_required_columns": missing_columns,
        "duplicate_rows": duplicate_rows,
        "missing_by_column": {
            str(col): int(count)
            for col, count in df.isna().sum().items()
            if int(count) > 0
        },
        "inconsistent_outcomes": inconsistent,
        "group_stats": group_stats.to_dict(orient="records"),
        "visit_chi_square": {
            "statistic": float(visit_chi2),
            "p_value": float(visit_p),
            "degrees_of_freedom": int(visit_dof),
        },
        "lifts_vs_control": arm_lifts,
        "channel_values": {
            str(k): int(v) for k, v in df["channel"].value_counts().items()
        },
        "zip_code_values": {
            str(k): int(v) for k, v in df["zip_code"].value_counts().items()
        },
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"File: {input_path}")
    print(f"Rows: {len(df):,}; Columns: {len(df.columns)}")
    print(f"Duplicate rows: {duplicate_rows}")
    print("Group summary:")
    print(group_stats.to_string(index=False))
    print(f"Visit chi-square p-value: {visit_p:.6g}")
    for arm, result in arm_lifts.items():
        print(
            f"{arm} vs No E-Mail: "
            f"visit +{result['visit']['absolute_lift']:.2%}, "
            f"conversion +{result['conversion']['absolute_lift']:.2%}, "
            f"spend/customer +{result['spend_per_customer_diff']:.2f}"
        )
    print(f"Report saved to: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

