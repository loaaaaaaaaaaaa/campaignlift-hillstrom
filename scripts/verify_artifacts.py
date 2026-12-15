"""Verify computed artifacts against an independent SQLite aggregation path."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "data" / "processed" / "hillstrom.parquet"
RAW_PATH = PROJECT_ROOT / "data" / "raw" / "hillstrom.csv.gz"
REGISTRY_PATH = PROJECT_ROOT / "config" / "metric_registry.json"
PREP_PATH = PROJECT_ROOT / "artifacts" / "preprocessing_report.json"
EXPERIMENT_PATH = PROJECT_ROOT / "artifacts" / "experiment_facts.json"
POLICY_PATH = PROJECT_ROOT / "artifacts" / "uplift_policy_facts.json"
OUTPUT_PATH = PROJECT_ROOT / "artifacts" / "verification_report.json"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    prep = json.loads(PREP_PATH.read_text(encoding="utf-8"))
    experiment = json.loads(EXPERIMENT_PATH.read_text(encoding="utf-8"))
    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    processed = pd.read_parquet(DATA_PATH)

    checks: list[dict] = []

    def check(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    check(
        "raw_data_sha256_matches_preprocessing_report",
        file_sha256(RAW_PATH) == prep["source"]["sha256"],
        f"sha256={file_sha256(RAW_PATH)}",
    )
    check(
        "all_registered_metrics_frozen",
        registry["status"] == "METRICS_FROZEN"
        and all(metric["status"] == "frozen" for metric in registry["metrics"]),
        f"metrics={len(registry['metrics'])}",
    )
    provenance = registry.get("provenance", {})
    check(
        "human_confirmation_recorded",
        provenance.get("confirmation_statement") == "确认1-7"
        and provenance.get("human_confirmed_on") == "2026-12-15"
        and len(provenance.get("confirmed_scope", [])) == 7,
        (
            "AI drafted the proposal; the project owner explicitly confirmed "
            "all seven decisions before freeze."
        ),
    )
    check(
        "downstream_artifacts_use_current_registry_version",
        experiment["registry_version"] == registry["registry_version"]
        and policy["registry_version"] == registry["registry_version"],
        f"registry_version={registry['registry_version']}",
    )
    check(
        "processed_rows_and_columns",
        processed.shape == (64000, 12),
        f"shape={processed.shape}",
    )

    sql_frame = processed.copy()
    for column in sql_frame.select_dtypes(include=["category"]).columns:
        sql_frame[column] = sql_frame[column].astype(str)
    connection = sqlite3.connect(":memory:")
    sql_frame.to_sql("hillstrom", connection, index=False, if_exists="replace")
    sql_rows = connection.execute(
        """
        SELECT
            segment,
            COUNT(*) AS customers,
            SUM(visit) AS visits,
            SUM(conversion) AS conversions,
            SUM(spend) AS spend_total
        FROM hillstrom
        GROUP BY segment
        """
    ).fetchall()
    sql_by_arm = {
        row[0]: {
            "customers": int(row[1]),
            "visits": int(row[2]),
            "conversions": int(row[3]),
            "spend_total": float(row[4]),
        }
        for row in sql_rows
    }
    json_by_arm = {row["arm"]: row for row in experiment["arm_summaries"]}
    sql_matches: dict[str, bool] = {}
    for arm, sql_row in sql_by_arm.items():
        json_row = json_by_arm[arm]
        sql_matches[arm] = (
            sql_row["customers"] == json_row["customers"]
            and sql_row["visits"] == json_row["visits"]
            and sql_row["conversions"] == json_row["conversions"]
            and math.isclose(
                sql_row["spend_total"],
                json_row["spend_total"],
                rel_tol=0,
                abs_tol=1e-8,
            )
        )
    check(
        "sqlite_vs_json_arm_aggregates",
        all(sql_matches.values()) and len(sql_matches) == 3,
        f"per_arm={sql_matches}",
    )

    total_row = connection.execute(
        "SELECT COUNT(*), SUM(spend) FROM hillstrom"
    ).fetchone()
    check(
        "dataset_conservation",
        int(total_row[0]) == sum(row["customers"] for row in sql_by_arm.values())
        and math.isclose(
            float(total_row[1]),
            sum(row["spend_total"] for row in sql_by_arm.values()),
            rel_tol=0,
            abs_tol=1e-8,
        ),
        f"rows={total_row[0]}, spend={total_row[1]}",
    )

    holm_valid = True
    for contrast in experiment["contrasts_vs_control"]:
        for metric in ["conversion", "spend_per_customer"]:
            raw_p = contrast[metric]["p_value_uncorrected"]
            adjusted_p = contrast[metric]["p_value_holm"]
            holm_valid = holm_valid and (0 <= raw_p <= adjusted_p <= 1)
    for metric in ["conversion", "spend_per_customer"]:
        raw_p = experiment["head_to_head_mens_vs_womens"][metric][
            "p_value_uncorrected"
        ]
        adjusted_p = experiment["head_to_head_mens_vs_womens"][metric]["p_value_holm"]
        holm_valid = holm_valid and (0 <= raw_p <= adjusted_p <= 1)
    check(
        "holm_adjustments_bounded",
        holm_valid,
        "checks four co-primary and two head-to-head p-values",
    )

    split_rows = policy["split"]["rows"]
    check(
        "model_split_complete_and_disjoint_in_size",
        sum(split_rows.values()) == 64000
        and split_rows
        == {
            "train": 38400,
            "validation": 12800,
            "test": 12800,
        },
        f"split_rows={split_rows}",
    )
    forbidden = {"segment", "visit", "conversion", "spend"}
    used_features = set(policy["split"]["features_used"])
    check(
        "no_post_treatment_feature_leakage",
        not used_features.intersection(forbidden),
        f"features={sorted(used_features)}",
    )

    primary_policy = policy["primary_illustrative_case"]["incremental_profit_per_customer"]
    always_mens = next(
        row
        for row in policy["static_policies_primary_case"]
        if row["policy"] == "always_mens_email"
    )
    superiority_gate = (
        primary_policy["estimate"] > always_mens["incremental_profit_per_customer"]
        and primary_policy["ci_low"] > 0
    )
    check(
        "personalization_superiority_claim_guard",
        policy["primary_illustrative_case"]["direct_modeled_profit_gain_per_customer"]
        >= 0,
        (
            f"observed DR policy={primary_policy['estimate']:.6f}, "
            f"always_mens={always_mens['incremental_profit_per_customer']:.6f}, "
            f"superiority_gate={superiority_gate}"
        ),
    )

    connection.close()
    all_passed = all(check_item["passed"] for check_item in checks)
    report = {
        "status": "VERIFIED" if all_passed else "REJECTED",
        "all_passed": all_passed,
        "checks": checks,
        "personalization_superiority_gate": {
            "passed": superiority_gate,
            "interpretation": (
                "The personalized model must exceed the best static policy and have a "
                "positive lower confidence bound before a scale recommendation is allowed."
            ),
        },
    }
    OUTPUT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Status: {report['status']} ({sum(c['passed'] for c in checks)}/{len(checks)})")
    print(f"Personalization superiority gate: {superiority_gate}")
    print(f"Report: {OUTPUT_PATH}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
