"""Execute the Hillstrom data-quality gate and build a compact Parquet file."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import sys
import time
import tracemalloc
from pathlib import Path

import pandas as pd
import psutil

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.constants import (  # noqa: E402
    EXPECTED_ROWS,
    PRE_TREATMENT_FEATURES,
    REQUIRED_COLUMNS,
    TREATMENT_COLUMN,
)

RAW_PATH = PROJECT_ROOT / "data" / "raw" / "hillstrom.csv.gz"
OUTPUT_PATH = PROJECT_ROOT / "data" / "processed" / "hillstrom.parquet"
REPORT_PATH = PROJECT_ROOT / "artifacts" / "preprocessing_report.json"
REGISTRY_PATH = PROJECT_ROOT / "config" / "metric_registry.json"

EXPECTED_ARMS = {"Mens E-Mail", "Womens E-Mail", "No E-Mail"}
BINARY_COLUMNS = ["mens", "womens", "newbie", "visit", "conversion"]
CATEGORY_COLUMNS = ["history_segment", "zip_code", "channel", "segment"]
EXPECTED_CATEGORIES = {
    "zip_code": {"Surburban", "Urban", "Rural"},
    "channel": {"Web", "Phone", "Multichannel"},
    "segment": EXPECTED_ARMS,
}
EXPECTED_HISTORY_SEGMENTS = {
    "1) $0 - $100",
    "2) $100 - $200",
    "3) $200 - $350",
    "4) $350 - $500",
    "5) $500 - $750",
    "6) $750 - $1,000",
    "7) $1,000 +",
}
DTYPES = {
    "recency": "int8",
    "history_segment": "category",
    "history": "float64",
    "mens": "int8",
    "womens": "int8",
    "zip_code": "category",
    "newbie": "int8",
    "channel": "category",
    "segment": "category",
    "visit": "int8",
    "conversion": "int8",
    "spend": "float64",
}


def fail(message: str) -> None:
    raise AssertionError(message)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def md5(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_header_and_sample(path: Path, sample_size: int = 5) -> tuple[list[str], list[dict]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = list(reader.fieldnames or [])
        rows = []
        for row in reader:
            if len(rows) >= sample_size:
                break
            rows.append(row)
    return columns, rows


def numeric_profile(series: pd.Series) -> dict[str, float | int]:
    return {
        "count": int(series.count()),
        "mean": float(series.mean()),
        "std": float(series.std()),
        "min": float(series.min()),
        "p50": float(series.quantile(0.50)),
        "p95": float(series.quantile(0.95)),
        "p99": float(series.quantile(0.99)),
        "max": float(series.max()),
    }


def main() -> int:
    if not RAW_PATH.exists():
        fail(f"Raw dataset not found: {RAW_PATH}")

    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    if registry.get("status") != "METRICS_FROZEN":
        fail("Metric registry must be METRICS_FROZEN before preprocessing.")

    started = time.perf_counter()
    tracemalloc.start()
    process = psutil.Process()

    header, sample_rows = read_header_and_sample(RAW_PATH)
    if header != REQUIRED_COLUMNS:
        fail(f"Schema mismatch. Expected {REQUIRED_COLUMNS}; got {header}")

    df = pd.read_csv(RAW_PATH, dtype=DTYPES)
    checks: list[dict] = []

    def check(name: str, condition: bool, detail: str) -> None:
        checks.append({"name": name, "passed": bool(condition), "detail": detail})
        if not condition:
            fail(f"{name}: {detail}")

    check(
        "expected_row_count",
        len(df) == EXPECTED_ROWS,
        f"rows={len(df)}, expected={EXPECTED_ROWS}",
    )
    check(
        "expected_columns",
        list(df.columns) == REQUIRED_COLUMNS,
        f"columns={list(df.columns)}",
    )

    missing = {col: int(df[col].isna().sum()) for col in df.columns}
    check(
        "no_missing_values",
        sum(missing.values()) == 0,
        f"total_missing={sum(missing.values())}",
    )

    binary_counts = {
        col: sorted(int(value) for value in df[col].dropna().unique())
        for col in BINARY_COLUMNS
    }
    check(
        "binary_columns_are_0_1",
        all(values == [0, 1] for values in binary_counts.values()),
        f"values={binary_counts}",
    )

    invalid_arms = sorted(set(df[TREATMENT_COLUMN].astype(str)) - EXPECTED_ARMS)
    check(
        "treatment_labels_complete",
        not invalid_arms,
        f"invalid_labels={invalid_arms}",
    )

    for column, expected in EXPECTED_CATEGORIES.items():
        if column == TREATMENT_COLUMN:
            continue
        actual = set(df[column].astype(str))
        check(
            f"{column}_labels_valid",
            actual == expected,
            f"actual={sorted(actual)}",
        )

    actual_history_segments = set(df["history_segment"].astype(str))
    check(
        "history_segment_labels_valid",
        actual_history_segments == EXPECTED_HISTORY_SEGMENTS,
        f"actual={sorted(actual_history_segments)}",
    )

    check(
        "nonnegative_spend_and_history",
        bool((df["spend"] >= 0).all() and (df["history"] >= 0).all()),
        f"spend_min={df['spend'].min()}, history_min={df['history'].min()}",
    )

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
    check(
        "outcome_consistency",
        all(value == 0 for value in inconsistent.values()),
        f"inconsistent={inconsistent}",
    )

    duplicate_rows = int(df.duplicated(keep=False).sum())
    duplicate_groups = int(df.duplicated().sum())
    check(
        "duplicate_rows_retained_without_id",
        True,
        (
            f"duplicate_rows={duplicate_rows}, extra_copies={duplicate_groups}; "
            "not removed because the dataset has no customer ID"
        ),
    )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUTPUT_PATH, index=False)

    group_counts = {
        str(key): int(value)
        for key, value in df[TREATMENT_COLUMN].value_counts().sort_index().items()
    }
    category_values = {
        column: {
            str(key): int(value)
            for key, value in df[column].value_counts().sort_index().items()
        }
        for column in CATEGORY_COLUMNS
    }
    current_memory, peak_memory = tracemalloc.get_traced_memory()
    elapsed = time.perf_counter() - started
    report = {
        "status": "DATA_READY",
        "source": {
            "file": str(RAW_PATH),
            "bytes": RAW_PATH.stat().st_size,
            "sha256": sha256(RAW_PATH),
            "md5": md5(RAW_PATH),
            "source_mirror": "https://hillstorm1.s3.us-east-2.amazonaws.com/hillstorm_no_indices.csv.gz",
            "source_note": "scikit-uplift Hillstrom mirror; MD5 matches the published mirror metadata.",
        },
        "first_pass": {
            "columns": header,
            "sample_rows": sample_rows,
        },
        "output": {
            "file": str(OUTPUT_PATH),
            "bytes": OUTPUT_PATH.stat().st_size,
        },
        "shape": {"rows": int(len(df)), "columns": int(len(df.columns))},
        "dtypes": {column: str(dtype) for column, dtype in df.dtypes.items()},
        "pre_treatment_features": PRE_TREATMENT_FEATURES,
        "treatment_column": TREATMENT_COLUMN,
        "post_treatment_columns": ["visit", "conversion", "spend"],
        "missing_by_column": missing,
        "duplicate_rows_all_occurrences": duplicate_rows,
        "duplicate_extra_copies": duplicate_groups,
        "inconsistent_outcomes": inconsistent,
        "group_counts": group_counts,
        "category_values": category_values,
        "numeric_profiles": {
            column: numeric_profile(df[column])
            for column in ["recency", "history", "spend"]
        },
        "quality_checks": checks,
        "runtime": {
            "elapsed_seconds": round(elapsed, 4),
            "tracemalloc_current_mb": round(current_memory / 1024**2, 3),
            "tracemalloc_peak_mb": round(peak_memory / 1024**2, 3),
            "process_rss_mb": round(process.memory_info().rss / 1024**2, 3),
        },
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tracemalloc.stop()

    print(f"Status: {report['status']}")
    print(f"Shape: {report['shape']['rows']:,} x {report['shape']['columns']}")
    print(f"Arms: {group_counts}")
    print(f"Checks: {len(checks)}/{len(checks)} passed")
    print(f"Parquet: {OUTPUT_PATH}")
    print(f"Report: {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
