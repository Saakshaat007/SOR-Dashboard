"""Forward-return labels."""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config


def forward_return_bps(mid: pd.Series, horizon: int = config.HORIZON) -> pd.Series:
    """Mid-price return from t to t + horizon, in basis points (NaN for the last rows)."""
    return (mid.shift(-horizon) / mid - 1) * 1e4


def make_labels(fwd_bps: pd.Series, threshold_bps: float = config.LABEL_THRESHOLD_BPS) -> pd.Series:
    """0 = Sell (falls by more than threshold), 1 = Hold, 2 = Buy (rises by more than threshold)."""
    y = np.where(fwd_bps > threshold_bps, 2, np.where(fwd_bps < -threshold_bps, 0, 1)).astype("float32")
    y[np.isnan(fwd_bps.to_numpy())] = np.nan
    return pd.Series(y, index=fwd_bps.index, name="label")


def label_distribution(fwd_bps: pd.Series, thresholds=(0.5, 1, 2, 3, 5, 8)) -> pd.DataFrame:
    """Share of Sell / Hold / Buy for several thresholds (threshold sensitivity)."""
    rows = []
    valid = fwd_bps.dropna()
    for t in thresholds:
        rows.append({
            "threshold_bps": t,
            "Sell": float((valid < -t).mean()),
            "Hold": float(((valid >= -t) & (valid <= t)).mean()),
            "Buy": float((valid > t).mean()),
        })
    return pd.DataFrame(rows)
