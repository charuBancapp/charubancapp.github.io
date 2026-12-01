"""Train and evaluate supervised models on fictional settlement batches."""
import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    average_precision_score, brier_score_loss, confusion_matrix, mean_absolute_error,
    mean_squared_error, precision_score, r2_score, recall_score, roc_auc_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = ("log_batch_value", "retry_count", "volume_change", "source_delay_hours", "cross_border")


def simulate(rows, seed):
    rng = np.random.default_rng(seed)
    day = np.arange(rows) // 100
    value = rng.normal(11, 1.2, rows)
    retries = rng.poisson(0.8, rows)
    change = rng.normal(0, 0.35, rows)
    delay = rng.gamma(1.6, 1.2, rows)
    cross_border = rng.binomial(1, 0.15, rows)
    score = (-4.8 + .55 * retries + .32 * delay + .8 * cross_border
             + 1.4 * (np.abs(change) > .5) + .35 * (retries >= 3) * (delay > 3))
    exception = rng.binomial(1, 1 / (1 + np.exp(-score)))
    close_hours = np.maximum(0, 2 + .7 * retries + .9 * delay + 1.5 * cross_border
                             + 2 * np.abs(change) + .15 * delay ** 2 + rng.normal(0, 1.4, rows))
    return day, np.column_stack((value, retries, change, delay, cross_border)), exception, close_hours


def triage_threshold(actual, scores):
    # Illustrative review economics in units per batch: 1 per review, 10 per missed exception.
    candidates = np.unique(np.r_[0, scores, 1])
    return min(candidates, key=lambda cutoff: (
        np.sum(scores >= cutoff) + 10 * np.sum((scores < cutoff) & (actual == 1)), -cutoff
    )).item()


def evaluate(rows, seed):
    day, features, exception, hours = simulate(rows, seed)
    validation_day, test_day = int(day[-1] * .6), int(day[-1] * .8)
    train = day < validation_day
    validation = (day >= validation_day) & (day < test_day)
    test = day >= test_day
    classifiers = {
        "prevalence_baseline": DummyClassifier(strategy="prior"),
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression()),
        "gradient_boosting": HistGradientBoostingClassifier(random_state=seed),
    }
    regressors = {
        "median_baseline": DummyRegressor(strategy="median"),
        "ridge": make_pipeline(StandardScaler(), Ridge()),
        "gradient_boosting": HistGradientBoostingRegressor(random_state=seed),
    }
    report = {
        "synthetic": True, "seed": seed, "features": FEATURES,
        "split": {"train": int(train.sum()), "validation": int(validation.sum()), "test": int(test.sum())},
        "test_exception_rate": exception[test].mean(),
        "classification": {}, "regression": {},
        "analysis": {
            "missing_values": int(np.isnan(features).sum()),
            "feature_means": {
                name: {"train": features[train, index].mean(), "test": features[test, index].mean()}
                for index, name in enumerate(FEATURES)
            },
            "exception_rate_by_source_delay": {
                label: float(exception[test & mask].mean()) if (test & mask).any() else None
                for label, mask in {
                    "up_to_3h": features[:, 3] <= 3, "over_3h": features[:, 3] > 3,
                }.items()
            },
        },
    }
    example = np.array([[11.5, 3, .7, 5, 1]])
    report["example_features"] = dict(zip(FEATURES, example[0]))
    for name, model in classifiers.items():
        model.fit(features[train], exception[train])
        cutoff = triage_threshold(exception[validation], model.predict_proba(features[validation])[:, 1])
        probability = model.predict_proba(features[test])[:, 1]
        decision = probability >= cutoff
        report["classification"][name] = {
            "average_precision": average_precision_score(exception[test], probability),
            "roc_auc": roc_auc_score(exception[test], probability),
            "brier_score": brier_score_loss(exception[test], probability),
            "threshold": cutoff,
            "precision": precision_score(exception[test], decision, zero_division=0),
            "recall": recall_score(exception[test], decision, zero_division=0),
            "review_rate": decision.mean(),
            "confusion_matrix": confusion_matrix(exception[test], decision, labels=[0, 1]).tolist(),
            "example_probability": model.predict_proba(example)[0, 1],
        }
    for name, model in regressors.items():
        model.fit(features[train], hours[train])
        prediction = np.maximum(0, model.predict(features[test]))
        report["regression"][name] = {
            "mae_hours": mean_absolute_error(hours[test], prediction),
            "rmse_hours": float(np.sqrt(mean_squared_error(hours[test], prediction))),
            "r_squared": r2_score(hours[test], prediction),
            "example_hours": float(max(0, model.predict(example)[0])),
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=12000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 3000 <= args.rows <= 100000:
        parser.error("--rows must be between 3000 and 100000")
    result = json.dumps(evaluate(args.rows, args.seed), indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    print(result)
