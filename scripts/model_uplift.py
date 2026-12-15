"""Train pre-treatment-only multi-arm models and simulate email policies."""

from __future__ import annotations

import json
import math
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import norm

os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.constants import (  # noqa: E402
    PRE_TREATMENT_FEATURES,
    TREATMENT_COLUMN,
)

DATA_PATH = PROJECT_ROOT / "data" / "processed" / "hillstrom.parquet"
REGISTRY_PATH = PROJECT_ROOT / "config" / "metric_registry.json"
OUTPUT_PATH = PROJECT_ROOT / "artifacts" / "uplift_policy_facts.json"

ARM_ORDER = ["No E-Mail", "Mens E-Mail", "Womens E-Mail"]
ARM_TO_INDEX = {arm: index for index, arm in enumerate(ARM_ORDER)}
NUMERIC_FEATURES = ["recency", "history"]
CATEGORICAL_FEATURES = [
    "history_segment",
    "mens",
    "womens",
    "zip_code",
    "newbie",
    "channel",
]


@dataclass
class TrainedModel:
    candidate: str
    models: list[Any]
    outcome: str


def make_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CATEGORICAL_FEATURES,
            ),
        ],
        verbose_feature_names_out=False,
    )


def make_candidates(outcome: str) -> dict[str, Any]:
    if outcome == "spend":
        return {
            "ridge": Pipeline(
                [
                    ("prep", make_preprocessor()),
                    ("model", Ridge(alpha=10.0)),
                ]
            ),
            "hist_gradient_boosting": Pipeline(
                [
                    ("prep", make_preprocessor()),
                    (
                        "model",
                        HistGradientBoostingRegressor(
                            max_iter=150,
                            learning_rate=0.05,
                            max_leaf_nodes=15,
                            min_samples_leaf=100,
                            l2_regularization=10.0,
                            early_stopping=False,
                            random_state=42,
                        ),
                    ),
                ]
            ),
        }
    return {
        "logistic": Pipeline(
            [
                ("prep", make_preprocessor()),
                (
                    "model",
                    LogisticRegression(
                        C=1.0,
                        max_iter=500,
                        solver="lbfgs",
                    ),
                ),
            ]
        ),
        "hist_gradient_boosting": Pipeline(
            [
                ("prep", make_preprocessor()),
                (
                    "model",
                    HistGradientBoostingClassifier(
                        max_iter=150,
                        learning_rate=0.05,
                        max_leaf_nodes=15,
                        min_samples_leaf=100,
                        l2_regularization=10.0,
                        early_stopping=False,
                        random_state=42,
                    ),
                ),
            ]
        ),
    }


def fit_t_learner(
    df: pd.DataFrame,
    outcome: str,
    candidate: str,
) -> TrainedModel:
    models: list[Any] = []
    for arm in ARM_ORDER:
        arm_df = df[df[TREATMENT_COLUMN] == arm]
        model = make_candidates(outcome)[candidate]
        model.fit(
            arm_df[PRE_TREATMENT_FEATURES],
            arm_df[outcome].to_numpy(dtype=np.float64 if outcome == "spend" else int),
        )
        models.append(model)
    return TrainedModel(candidate=candidate, models=models, outcome=outcome)


def predict_potential_outcomes(
    model: TrainedModel,
    frame: pd.DataFrame,
) -> np.ndarray:
    predictions = np.column_stack(
        [
            arm_model.predict(frame[PRE_TREATMENT_FEATURES])
            for arm_model in model.models
        ]
    ).astype(float)
    if model.outcome == "spend":
        predictions = np.maximum(predictions, 0.0)
    else:
        predictions = np.clip(predictions, 0.0, 1.0)
    return predictions


def arm_indices(df: pd.DataFrame) -> np.ndarray:
    return df[TREATMENT_COLUMN].map(ARM_TO_INDEX).to_numpy(dtype=int)


def direct_policy_values(
    observed_outcome: np.ndarray,
    observed_arm: np.ndarray,
    potential_outcomes: np.ndarray,
    policy_arm: np.ndarray,
    propensities: np.ndarray,
) -> np.ndarray:
    """Doubly robust influence-style values for each row."""
    row_index = np.arange(len(observed_arm))
    selected_prediction = potential_outcomes[row_index, policy_arm]
    selected_propensity = propensities[policy_arm]
    correction = (
        (observed_arm == policy_arm)
        * (observed_outcome - selected_prediction)
        / selected_propensity
    )
    return selected_prediction + correction


def policy_gain_vector(
    observed_outcome: np.ndarray,
    observed_arm: np.ndarray,
    potential_outcomes: np.ndarray,
    policy_arm: np.ndarray,
    propensities: np.ndarray,
) -> np.ndarray:
    policy_values = direct_policy_values(
        observed_outcome,
        observed_arm,
        potential_outcomes,
        policy_arm,
        propensities,
    )
    control_arm = np.zeros(len(observed_arm), dtype=int)
    control_values = direct_policy_values(
        observed_outcome,
        observed_arm,
        potential_outcomes,
        control_arm,
        propensities,
    )
    return policy_values - control_values


def bootstrap_mean_ci(
    values: np.ndarray,
    replicates: int = 2000,
    seed: int = 42,
) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    n = len(values)
    means = np.empty(replicates, dtype=float)
    for index in range(replicates):
        means[index] = values[rng.integers(0, n, size=n)].mean()
    return {
        "estimate": float(values.mean()),
        "ci_low": float(np.quantile(means, 0.025)),
        "ci_high": float(np.quantile(means, 0.975)),
    }


def qini_summary(
    observed_outcome: np.ndarray,
    treatment_indicator: np.ndarray,
    score: np.ndarray,
    treatment_fraction_in_subset: float,
) -> dict[str, float]:
    order = np.argsort(-score, kind="mergesort")
    y = observed_outcome[order].astype(float)
    z = treatment_indicator[order].astype(int)
    n = len(y)
    cumulative_treated_outcome = np.cumsum(y * z)
    cumulative_control_outcome = np.cumsum(y * (1 - z))
    cumulative_treated_count = np.cumsum(z)
    cumulative_control_count = np.cumsum(1 - z)

    qini_gain = np.zeros(n, dtype=float)
    valid = cumulative_control_count > 0
    qini_gain[valid] = (
        cumulative_treated_outcome[valid]
        - cumulative_control_outcome[valid]
        * cumulative_treated_count[valid]
        / cumulative_control_count[valid]
    )
    endpoint = float(qini_gain[-1])
    area = float(np.trapezoid(qini_gain, dx=1 / n))
    random_area = 0.5 * endpoint
    coefficient = area - random_area
    return {
        "qini_auc": area,
        "qini_coefficient": coefficient,
        "qini_normalized": (
            coefficient / abs(endpoint) if abs(endpoint) > 1e-12 else 0.0
        ),
        "curve_endpoint": endpoint,
        "treatment_fraction_in_subset": float(treatment_fraction_in_subset),
    }


def evaluation_dictionary(
    observed_outcome: np.ndarray,
    observed_arm: np.ndarray,
    potential_outcomes: np.ndarray,
    policy_arm: np.ndarray,
    propensities: np.ndarray,
    seed: int = 42,
) -> dict[str, float]:
    gain = policy_gain_vector(
        observed_outcome,
        observed_arm,
        potential_outcomes,
        policy_arm,
        propensities,
    )
    return bootstrap_mean_ci(gain, seed=seed)


def main() -> int:
    started = time.perf_counter()
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    if registry.get("status") != "METRICS_FROZEN":
        raise AssertionError("Metric registry is not frozen.")

    df = pd.read_parquet(DATA_PATH)
    if len(df) != 64000:
        raise AssertionError("Expected 64,000 rows.")

    # Stratify on treatment and conversion so rare converters are represented in all splits.
    strata = df[TREATMENT_COLUMN].astype(str) + "|" + df["conversion"].astype(str)
    all_indices = np.arange(len(df))
    trainval_idx, test_idx = train_test_split(
        all_indices,
        test_size=0.20,
        random_state=42,
        stratify=strata,
    )
    train_idx, validation_idx = train_test_split(
        trainval_idx,
        test_size=0.25,
        random_state=42,
        stratify=strata.iloc[trainval_idx],
    )
    train = df.iloc[train_idx].copy()
    validation = df.iloc[validation_idx].copy()
    test = df.iloc[test_idx].copy()

    train_arm_indices = arm_indices(train)
    train_counts = np.bincount(train_arm_indices, minlength=3)
    propensities = train_counts / train_counts.sum()

    candidate_results: dict[str, list[dict]] = {"spend": [], "conversion": []}
    selected_candidates: dict[str, str] = {}
    evaluation_candidates: dict[str, str] = {}
    selection_notes: dict[str, dict] = {}
    for outcome in ["spend", "conversion"]:
        validation_observed_arm = arm_indices(validation)
        validation_observed_outcome = validation[outcome].to_numpy(dtype=float)
        for candidate in make_candidates(outcome):
            trained = fit_t_learner(train, outcome, candidate)
            validation_predictions = predict_potential_outcomes(trained, validation)
            policy_arm = np.argmax(validation_predictions, axis=1)
            gain = evaluation_dictionary(
                validation_observed_outcome,
                validation_observed_arm,
                validation_predictions,
                policy_arm,
                propensities,
                seed=42,
            )
            validation_qini = []
            for arm_index, arm in [(1, "Mens E-Mail"), (2, "Womens E-Mail")]:
                subset_mask = np.isin(validation_observed_arm, [0, arm_index])
                treatment_indicator = (
                    validation_observed_arm[subset_mask] == arm_index
                ).astype(int)
                score = (
                    validation_predictions[subset_mask, arm_index]
                    - validation_predictions[subset_mask, 0]
                )
                validation_qini.append(
                    qini_summary(
                        validation_observed_outcome[subset_mask],
                        treatment_indicator,
                        score,
                        float(treatment_indicator.mean()),
                    )
                )
            candidate_results[outcome].append(
                {
                    "candidate": candidate,
                    "validation_policy_gain_vs_no_email": gain["estimate"],
                    "validation_gain_ci_low": gain["ci_low"],
                    "validation_gain_ci_high": gain["ci_high"],
                    "validation_send_rate": float(np.mean(policy_arm != 0)),
                    "action_mix": {
                        ARM_ORDER[index]: int(np.sum(policy_arm == index))
                        for index in range(3)
                    },
                    "validation_mean_qini_normalized": float(
                        np.mean([row["qini_normalized"] for row in validation_qini])
                    ),
                }
            )
        score_key = (
            "validation_policy_gain_vs_no_email"
            if outcome == "spend"
            else "validation_mean_qini_normalized"
        )
        best_score = max(row[score_key] for row in candidate_results[outcome])
        winners = [
            row["candidate"]
            for row in candidate_results[outcome]
            if math.isclose(row[score_key], best_score, rel_tol=0, abs_tol=1e-12)
        ]
        selection_notes[outcome] = {
            "selection_metric": score_key,
            "best_score": float(best_score),
            "tied_winners": winners,
            "unique_winner": len(winners) == 1,
            "fallback_used_for_evaluation": (
                winners[0] if len(winners) > 1 else None
            ),
        }
        if len(winners) == 1:
            selected_candidates[outcome] = winners[0]
            evaluation_candidates[outcome] = winners[0]
        else:
            selected_candidates[outcome] = "not_uniquely_selected"
            evaluation_candidates[outcome] = winners[0]

    # Refit the selected candidate, or the deterministic fallback after a tie,
    # on train + validation; the test set is untouched.
    trainval = pd.concat([train, validation], ignore_index=True)
    final_models = {
        outcome: fit_t_learner(trainval, outcome, evaluation_candidates[outcome])
        for outcome in ["spend", "conversion"]
    }
    test_spend_predictions = predict_potential_outcomes(final_models["spend"], test)
    test_conversion_predictions = predict_potential_outcomes(
        final_models["conversion"], test
    )
    test_observed_arm = arm_indices(test)
    test_spend = test["spend"].to_numpy(dtype=float)
    test_conversion = test["conversion"].to_numpy(dtype=float)

    # Validate that evaluated policies use only pre-treatment features.
    assert not set(PRE_TREATMENT_FEATURES).intersection(
        {"segment", "visit", "conversion", "spend"}
    )

    scenario_results: list[dict] = []
    scenario_index = 0
    for margin in registry["policy_assumptions"]["gross_margin_grid"]:
        for cost in registry["policy_assumptions"]["email_cost_grid"]:
            scenario_index += 1
            profit_predictions = margin * test_spend_predictions
            profit_predictions[:, 1:] -= cost
            policy_arm = np.argmax(profit_predictions, axis=1)
            direct_profit_gain = float(
                np.mean(
                    profit_predictions[np.arange(len(test)), policy_arm]
                    - profit_predictions[:, 0]
                )
            )
            observed_cost = np.where(test_observed_arm == 0, 0.0, cost)
            observed_profit = margin * test_spend - observed_cost
            profit_gain = policy_gain_vector(
                observed_profit,
                test_observed_arm,
                profit_predictions,
                policy_arm,
                propensities,
            )
            profit_ci = bootstrap_mean_ci(
                profit_gain,
                seed=1000 + scenario_index,
            )
            spend_gain = evaluation_dictionary(
                test_spend,
                test_observed_arm,
                test_spend_predictions,
                policy_arm,
                propensities,
                seed=2000 + scenario_index,
            )
            conversion_gain = evaluation_dictionary(
                test_conversion,
                test_observed_arm,
                test_conversion_predictions,
                policy_arm,
                propensities,
                seed=3000 + scenario_index,
            )
            scenario_results.append(
                {
                    "gross_margin": margin,
                    "email_cost": cost,
                    "email_send_rate": float(np.mean(policy_arm != 0)),
                    "action_mix": {
                        ARM_ORDER[index]: int(np.sum(policy_arm == index))
                        for index in range(3)
                    },
                    "direct_modeled_profit_gain_per_customer": direct_profit_gain,
                    "incremental_profit_per_customer": profit_ci,
                    "incremental_spend_per_customer": spend_gain,
                    "incremental_conversion_rate": conversion_gain,
                }
            )

    primary_case = registry["policy_assumptions"]["primary_illustrative_case"]
    primary_scenario = next(
        row
        for row in scenario_results
        if math.isclose(row["gross_margin"], primary_case["gross_margin"])
        and math.isclose(row["email_cost"], primary_case["email_cost"])
    )
    primary_profit_ci = primary_scenario["incremental_profit_per_customer"]
    implied_se = (
        primary_profit_ci["ci_high"] - primary_profit_ci["ci_low"]
    ) / (2 * norm.ppf(0.975))
    primary_policy_diagnostics = {
        "implied_standard_error": float(implied_se),
        "approximate_mde_80_power": float(
            (norm.ppf(0.975) + norm.ppf(0.80)) * implied_se
        ),
        "approximate_mde_90_power": float(
            (norm.ppf(0.975) + norm.ppf(0.90)) * implied_se
        ),
        "interpretation": (
            "Approximate minimum detectable effect for the current DR policy estimator; "
            "it does not establish that personalization opportunity is absent."
        ),
    }

    # Static policies use the randomized test-arm means, which are unbiased.
    static_policies: list[dict] = []
    control_spend = test_spend[test_observed_arm == 0]
    control_conversion = test_conversion[test_observed_arm == 0]
    for arm_index, label in [
        (0, "always_no_email"),
        (1, "always_mens_email"),
        (2, "always_womens_email"),
    ]:
        arm_spend = test_spend[test_observed_arm == arm_index]
        arm_conversion = test_conversion[test_observed_arm == arm_index]
        inc_spend = (
            0.0
            if arm_index == 0
            else float(arm_spend.mean() - control_spend.mean())
        )
        inc_conversion = (
            0.0
            if arm_index == 0
            else float(arm_conversion.mean() - control_conversion.mean())
        )
        static_policies.append(
            {
                "policy": label,
                "email_send_rate": 0.0 if arm_index == 0 else 1.0,
                "incremental_spend_per_customer": inc_spend,
                "incremental_conversion_rate": inc_conversion,
                "incremental_profit_per_customer": (
                    primary_case["gross_margin"] * inc_spend
                    - (0.0 if arm_index == 0 else primary_case["email_cost"])
                ),
                "evaluation_note": "Direct randomized test-arm mean; no model adjustment.",
            }
        )

    qini_results: list[dict] = []
    for arm_index, arm in [(1, "Mens E-Mail"), (2, "Womens E-Mail")]:
        subset_mask = np.isin(test_observed_arm, [0, arm_index])
        treatment_indicator = (test_observed_arm[subset_mask] == arm_index).astype(int)
        for outcome, predictions, observed in [
            ("spend", test_spend_predictions, test_spend),
            ("conversion", test_conversion_predictions, test_conversion),
        ]:
            score = predictions[subset_mask, arm_index] - predictions[subset_mask, 0]
            result = qini_summary(
                observed[subset_mask],
                treatment_indicator,
                score,
                float(treatment_indicator.mean()),
            )
            qini_results.append({"arm": arm, "outcome": outcome, **result})

    output = {
        "status": "ANALYZED",
        "registry_version": registry["registry_version"],
        "split": {
            "rows": {
                "train": int(len(train)),
                "validation": int(len(validation)),
                "test": int(len(test)),
            },
            "shares": {"train": 0.60, "validation": 0.20, "test": 0.20},
            "seed": 42,
            "stratified_by": ["segment", "conversion"],
            "features_used": PRE_TREATMENT_FEATURES,
            "excluded_from_features": ["segment", "visit", "conversion", "spend"],
        },
        "estimated_train_propensities": {
            ARM_ORDER[index]: float(propensities[index]) for index in range(3)
        },
        "candidate_results": candidate_results,
        "selected_candidates": selected_candidates,
        "evaluation_candidates": evaluation_candidates,
        "selection_notes": selection_notes,
        "policy_assumption_interpretation": (
            "Profit simulations assume profit = gross_margin * incremental_spend - email_cost. "
            "These assumptions are not observed in Hillstrom and are sensitivity scenarios only."
        ),
        "primary_illustrative_case": primary_scenario,
        "primary_policy_diagnostics": primary_policy_diagnostics,
        "scenario_grid": scenario_results,
        "static_policies_primary_case": static_policies,
        "qini_test": qini_results,
        "method_notes": [
            "T-learners fit a separate outcome model in each randomized arm using pre-treatment features only.",
            "Validation selects model family; tied candidates are reported as not uniquely selected, with a deterministic fallback for evaluation.",
            "Final evaluation uses an untouched 20% holdout.",
            "Policy gains versus no email use doubly robust influence-style scores with validation-estimated arm propensities.",
            "Bootstrap intervals are conditional on the selected models and are sensitivity diagnostics, not launch guarantees.",
            "Negative Qini values indicate that model ranking did not beat the random-targeting benchmark in that arm; they are reported as diagnostics.",
        ],
        "runtime_seconds": round(time.perf_counter() - started, 4),
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(
        f"Selected candidates: {selected_candidates}; "
        f"evaluation candidates: {evaluation_candidates}"
    )
    print(
        "Primary scenario: "
        f"margin={primary_case['gross_margin']:.0%}, cost=${primary_case['email_cost']:.2f}"
    )
    print(
        "Policy: "
        f"send_rate={primary_scenario['email_send_rate']:.2%}, "
        f"incremental profit/customer="
        f"${primary_scenario['incremental_profit_per_customer']['estimate']:.4f} "
        f"[{primary_scenario['incremental_profit_per_customer']['ci_low']:.4f}, "
        f"{primary_scenario['incremental_profit_per_customer']['ci_high']:.4f}]"
    )
    print(f"Facts saved to: {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
