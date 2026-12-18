"""Model zoo, training and evaluation."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score,
                             log_loss, precision_recall_fscore_support)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight

from . import config

# LightGBM >= 4.6 renames eval_set; keep the classic API so older versions still work.
warnings.filterwarnings("ignore", message=".*eval_set.*deprecated.*")


def train_logistic(X: pd.DataFrame, y: np.ndarray):
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=2000, class_weight="balanced", C=0.5),
    )
    model.fit(X, y)
    return model


def train_lightgbm(X, y, X_val, y_val):
    import lightgbm as lgb

    model = lgb.LGBMClassifier(
        objective="multiclass", n_estimators=3000, learning_rate=0.05, num_leaves=15,
        min_child_samples=2000, subsample=0.8, subsample_freq=1, colsample_bytree=0.7,
        reg_lambda=5.0, class_weight="balanced", random_state=config.RANDOM_STATE, verbose=-1,
    )
    model.fit(
        X, y, eval_set=[(X_val, y_val)],
        eval_sample_weight=[compute_sample_weight("balanced", y_val)],
        callbacks=[lgb.early_stopping(100, verbose=False)],
    )
    return model


def train_xgboost(X, y, X_val, y_val):
    import xgboost as xgb

    model = xgb.XGBClassifier(
        objective="multi:softprob", num_class=3, n_estimators=3000, learning_rate=0.05,
        max_depth=4, min_child_weight=200, subsample=0.8, colsample_bytree=0.7, reg_lambda=5.0,
        tree_method="hist", eval_metric="mlogloss", early_stopping_rounds=100,
        random_state=config.RANDOM_STATE, n_jobs=-1,
    )
    model.fit(
        X, y, sample_weight=compute_sample_weight("balanced", y),
        eval_set=[(X_val, y_val)], sample_weight_eval_set=[compute_sample_weight("balanced", y_val)],
        verbose=False,
    )
    return model


def evaluate(y_true: np.ndarray, y_pred: np.ndarray, proba: np.ndarray | None = None) -> dict:
    """Classification metrics plus a 'directional precision' check on non-Hold calls."""
    labels = [0, 1, 2]
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, average=None, zero_division=0)
    out = {
        "accuracy": accuracy_score(y_true, y_pred),
        "balanced_accuracy": balanced_accuracy_score(y_true, y_pred),
        "macro_f1": f1_score(y_true, y_pred, average="macro", labels=labels, zero_division=0),
        "weighted_f1": f1_score(y_true, y_pred, average="weighted", labels=labels, zero_division=0),
        "log_loss": float(log_loss(y_true, proba, labels=labels)) if proba is not None else None,
        "per_class": {
            config.CLASS_NAMES[k]: {"precision": float(p[k]), "recall": float(r[k]),
                                    "f1": float(f[k]), "support": int(s[k])}
            for k in labels
        },
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
    }
    # When the model calls a direction, how often is the realised move in that direction
    # (and past the threshold)? This is what a trader actually cares about.
    calls = y_pred != 1
    out["directional_calls"] = int(calls.sum())
    out["directional_precision"] = float((y_pred[calls] == y_true[calls]).mean()) if calls.any() else None
    return {k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in out.items()}


def importance_frame(model, feature_names: list[str]) -> pd.DataFrame:
    """Normalised gain importance for tree models."""
    if hasattr(model, "booster_"):          # LightGBM
        gain = model.booster_.feature_importance(importance_type="gain")
    elif hasattr(model, "get_booster"):     # XGBoost
        score = model.get_booster().get_score(importance_type="gain")
        gain = np.array([score.get(n, 0.0) for n in feature_names])
    else:
        raise TypeError("unsupported model")
    gain = np.asarray(gain, dtype=float)
    return (pd.DataFrame({"feature": feature_names, "importance": gain / gain.sum()})
            .sort_values("importance", ascending=False).reset_index(drop=True))
