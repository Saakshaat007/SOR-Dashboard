"""Causal microstructure features.

Every feature at time t uses only information available at or before t, so the
features are safe to feed a model that predicts the future. Raw price levels
(mid price, EMAs, lagged prices) are deliberately excluded: they are
non-stationary and let a model memorise the price regime instead of learning
order-flow dynamics. Combined with a random train/test split, they produced the optimistic
~82% accuracy of an earlier model on this dataset (see notebook 02).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import ASK_PX, ASK_SZ, BID_PX, BID_SZ

EPS = 1e-9


def book_basics(df: pd.DataFrame) -> pd.DataFrame:
    """Mid price, spread and simple imbalance measures (also used by the dashboard)."""
    out = pd.DataFrame(index=df.index)
    b1, a1 = df["bid_px_1"], df["ask_px_1"]
    bq1, aq1 = df["bid_sz_1"].astype("float64"), df["ask_sz_1"].astype("float64")
    out["mid"] = (b1 + a1) / 2
    out["spread"] = a1 - b1
    out["obi_l1"] = (bq1 - aq1) / (bq1 + aq1 + EPS)
    bid_vol = df[BID_SZ].sum(axis=1).astype("float64")
    ask_vol = df[ASK_SZ].sum(axis=1).astype("float64")
    out["bid_vol_l10"] = bid_vol
    out["ask_vol_l10"] = ask_vol
    out["obi_l10"] = (bid_vol - ask_vol) / (bid_vol + ask_vol + EPS)
    return out


def order_flow_imbalance(df: pd.DataFrame) -> pd.Series:
    """Best-level order flow imbalance (Cont, Kukanov & Stoikov, 2014).

    Positive values mean net buying pressure arrived at the top of the book
    between two snapshots: bids added or raised, or asks consumed or lifted.
    """
    pb, qb = df["bid_px_1"], df["bid_sz_1"].astype("float64")
    pa, qa = df["ask_px_1"], df["ask_sz_1"].astype("float64")
    pb0, qb0, pa0, qa0 = pb.shift(1), qb.shift(1), pa.shift(1), qa.shift(1)
    e = (
        (pb >= pb0) * qb
        - (pb <= pb0) * qb0
        - (pa <= pa0) * qa
        + (pa >= pa0) * qa0
    )
    e.iloc[0] = 0.0
    return e.astype("float64")


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return a feature matrix aligned with ``df`` (rows with insufficient history are NaN)."""
    base = book_basics(df)
    f = pd.DataFrame(index=df.index)
    mid = base["mid"]
    logmid = np.log(mid)

    # --- Spread & price formation -------------------------------------------------
    f["spread_bps"] = base["spread"] / mid * 1e4
    bq1, aq1 = df["bid_sz_1"].astype("float64"), df["ask_sz_1"].astype("float64")
    micro = (df["bid_px_1"] * aq1 + df["ask_px_1"] * bq1) / (bq1 + aq1 + EPS)
    f["microprice_dev_bps"] = (micro - mid) / mid * 1e4

    # --- Order book imbalance at several depths ------------------------------------
    f["obi_l1"] = base["obi_l1"]
    for k in (3, 5):
        bv = df[BID_SZ[:k]].sum(axis=1).astype("float64")
        av = df[ASK_SZ[:k]].sum(axis=1).astype("float64")
        f[f"obi_l{k}"] = (bv - av) / (bv + av + EPS)
    f["obi_l10"] = base["obi_l10"]
    w = 1.0 / np.arange(1, len(BID_SZ) + 1)            # closer levels weigh more
    bw = (df[BID_SZ].to_numpy("float64") * w).sum(axis=1)
    aw = (df[ASK_SZ].to_numpy("float64") * w).sum(axis=1)
    f["obi_weighted"] = (bw - aw) / (bw + aw + EPS)

    # --- Depth & liquidity -----------------------------------------------------------
    f["log_depth_l10"] = np.log1p(base["bid_vol_l10"] + base["ask_vol_l10"])
    f["depth_ratio_l10"] = np.log((base["bid_vol_l10"] + EPS) / (base["ask_vol_l10"] + EPS))
    f["book_width_bps"] = (df[ASK_PX[-1]] - df[BID_PX[-1]]) / mid * 1e4

    # --- Order flow imbalance, normalised by typical top-of-book depth ------------
    ofi = order_flow_imbalance(df)
    depth1 = (bq1 + aq1).rolling(240, min_periods=40).mean()
    for k in (4, 20, 120):
        f[f"ofi_{k}"] = ofi.rolling(k, min_periods=k).sum() / (depth1 + EPS)

    # --- Momentum (log returns in bps over 1 s ... 60 s) ----------------------------
    for k in (4, 20, 40, 120, 240):
        f[f"ret_{k}"] = (logmid - logmid.shift(k)) * 1e4

    # --- Realised volatility & activity ---------------------------------------------
    r1 = logmid.diff() * 1e4
    for k in (40, 240, 1200):
        f[f"vol_{k}"] = r1.rolling(k, min_periods=k // 2).std()
    f["mid_moves_240"] = (r1 != 0).astype("float64").rolling(240, min_periods=120).mean()

    # --- Persistence of imbalance -----------------------------------------------------
    f["obi_l1_mean_20"] = base["obi_l1"].rolling(20, min_periods=20).mean()
    f["obi_l1_mean_120"] = base["obi_l1"].rolling(120, min_periods=120).mean()
    f["obi_l1_std_120"] = base["obi_l1"].rolling(120, min_periods=120).std()
    f["obi_l10_change_20"] = base["obi_l10"] - base["obi_l10"].shift(20)

    # --- Time of day (crypto trades 24/7, but activity is not uniform) ------------
    if "time" in df:
        hour = df["time"].dt.hour + df["time"].dt.minute / 60
        f["hour_sin"] = np.sin(2 * np.pi * hour / 24)
        f["hour_cos"] = np.cos(2 * np.pi * hour / 24)

    return f.astype("float32")


FEATURE_GROUPS = {
    "Imbalance": ["obi_l1", "obi_l3", "obi_l5", "obi_l10", "obi_weighted",
                  "obi_l1_mean_20", "obi_l1_mean_120", "obi_l1_std_120", "obi_l10_change_20"],
    "Order flow": ["ofi_4", "ofi_20", "ofi_120"],
    "Price formation": ["spread_bps", "microprice_dev_bps", "book_width_bps"],
    "Liquidity": ["log_depth_l10", "depth_ratio_l10"],
    "Momentum": ["ret_4", "ret_20", "ret_40", "ret_120", "ret_240"],
    "Volatility & activity": ["vol_40", "vol_240", "vol_1200", "mid_moves_240"],
    "Time": ["hour_sin", "hour_cos"],
}


def feature_group(name: str) -> str:
    for group, names in FEATURE_GROUPS.items():
        if name in names:
            return group
    return "Other"
