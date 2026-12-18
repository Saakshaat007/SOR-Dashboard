"""Unit tests for the decision logic, features, labels and split (run with `pytest`)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sor import backtest, config, data, features, labels, signals, split  # noqa: E402


@pytest.fixture(scope="module")
def sample():
    return data.load_sample()


def toy_book(n=300, seed=0):
    """A small synthetic 10-level book with a random-walk mid price."""
    rng = np.random.default_rng(seed)
    mid = 20000 + np.cumsum(rng.choice([-0.1, 0, 0.1], size=n))
    df = pd.DataFrame({"ts": np.arange(n) * 250 + 1_673_000_000_000})
    for i in range(1, config.LEVELS + 1):
        df[f"bid_px_{i}"] = mid - 0.05 - 0.1 * (i - 1)
        df[f"ask_px_{i}"] = mid + 0.05 + 0.1 * (i - 1)
        df[f"bid_sz_{i}"] = rng.uniform(0.1, 5, n).astype("float32")
        df[f"ask_sz_{i}"] = rng.uniform(0.1, 5, n).astype("float32")
    df["time"] = pd.to_datetime(df["ts"], unit="ms")
    return df


# ----------------------------------------------------------------------- data
def test_sample_schema(sample):
    assert len(sample) == 20_000
    assert sample["ts"].is_monotonic_increasing
    assert (sample["ask_px_1"] > sample["bid_px_1"]).all(), "book must never be crossed"
    assert (sample["bid_px_1"] >= sample["bid_px_2"]).all()
    assert (sample["ask_px_2"] >= sample["ask_px_1"]).all()


# ------------------------------------------------------------------- signals
def test_heat_score_bounds_and_midpoint():
    s = signals.heat_score(pd.Series([-1.0, 0.0, 1.0]), pd.Series([-1.0, 0.0, 1.0]))
    assert s.tolist() == [0.0, 50.0, 100.0]


def test_rule_signal_requires_both_conditions():
    obi1 = pd.Series([0.5, 0.5, -0.5, -0.5, 0.1])
    obi10 = pd.Series([0.2, -0.2, -0.2, 0.2, 0.9])
    assert signals.rule_signal(obi1, obi10).tolist() == ["BUY", "NEUTRAL", "SELL", "NEUTRAL", "NEUTRAL"]


def test_routing_matrix():
    sig = pd.Series(["BUY", "BUY", "SELL", "SELL", "NEUTRAL"])
    spread = pd.Series([0.1, 0.5, 0.1, 0.5, 0.1])
    assert signals.route(sig, spread).tolist() == [
        "Aggressive Taker", "Liquidity-Seeking Sweep", "Passive Maker", "Split Order (TWAP)", "Low-Latency Standby"]


def test_signal_class_mapping():
    assert signals.signal_to_class(pd.Series(["SELL", "NEUTRAL", "BUY"])).tolist() == [0, 1, 2]


# ------------------------------------------------------------------ features
def test_imbalance_in_range(sample):
    f = features.build_features(sample.iloc[:3000])
    for col in ["obi_l1", "obi_l3", "obi_l5", "obi_l10", "obi_weighted"]:
        assert f[col].between(-1, 1).all(), col


def test_features_are_causal():
    """Changing the future must not change features computed for the past."""
    df = toy_book()
    a = features.build_features(df)
    df2 = df.copy()
    df2.loc[200:, "bid_sz_1"] = 999.0           # perturb the future only
    df2.loc[200:, "ask_px_1"] += 5.0
    b = features.build_features(df2)
    pd.testing.assert_frame_equal(a.iloc[:200], b.iloc[:200])


def test_ofi_sign():
    """A bid that grows at an unchanged price is buying pressure (positive OFI)."""
    df = toy_book(3)
    for c in [c for c in df if c.endswith("_px_1")]:
        df[c] = df[c].iloc[0]
    df["bid_sz_1"] = [1.0, 3.0, 3.0]
    df["ask_sz_1"] = [2.0, 2.0, 2.0]
    assert features.order_flow_imbalance(df).tolist() == [0.0, 2.0, 0.0]


# -------------------------------------------------------------------- labels
def test_forward_return_and_labels():
    mid = pd.Series([100.0, 100.0, 100.05, 99.9])
    fwd = labels.forward_return_bps(mid, horizon=1)
    assert np.isclose(fwd.iloc[1], 5.0)
    y = labels.make_labels(fwd, threshold_bps=2.0)
    assert y.iloc[0] == 1 and y.iloc[1] == 2 and y.iloc[2] == 0 and np.isnan(y.iloc[3])


# --------------------------------------------------------------------- split
def test_split_is_chronological_with_purge():
    t = pd.Series(pd.date_range("2023-01-15", "2023-01-20", freq="1h"))
    p = split.chronological_split(t, horizon=3, train_end="2023-01-16", val_end="2023-01-18")
    order = {"train": 0, "val": 1, "test": 2}
    codes = p[p != "purge"].map(order).to_numpy()
    assert (np.diff(codes) >= 0).all(), "partitions must not interleave"
    assert (p == "purge").sum() == 6, "horizon rows purged at both boundaries"
    last_train = t[p == "train"].max()
    first_val = t[p == "val"].min()
    assert first_val - last_train > pd.Timedelta(hours=3)


# ------------------------------------------------------------------ backtest
def test_backtest_trades_do_not_overlap():
    score = np.ones(100)
    fwd = np.full(100, 1.0)
    spread = np.zeros(100)
    tr = backtest.run(score, fwd, spread, horizon=10, tau=0.5)
    assert len(tr) == 9 and (np.diff(tr["i"]) >= 10).all()
    s = backtest.summary(tr)
    assert s["hit_rate"] == 1.0 and s["avg_net_bps"] == 1.0


def test_backtest_costs():
    tr = backtest.run(np.array([1.0, 0, 0]), np.array([2.0, 0, 0]), np.array([0.4, 0.4, 0.4]), horizon=1, tau=0.5,
                      fee_bps_per_side=0.5)
    assert np.isclose(tr["net_bps"].iloc[0], 2.0 - 0.4 - 1.0)
