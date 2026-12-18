"""The SQL layer must give the same answers as the Python pipeline (run on the bundled sample)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sor import data, features, labels, signals, sqlstore  # noqa: E402


@pytest.fixture(scope="module")
def con():
    return sqlstore.connect(use_sample=True)


@pytest.fixture(scope="module")
def ref():
    df = data.load_sample()
    b = features.book_basics(df)
    return df, b, signals.rule_signal(b["obi_l1"], b["obi_l10"])


def test_every_query_runs(con):
    for name in sqlstore.queries():
        df, _ = sqlstore.run(con, name)
        assert len(df) > 0, name


def test_data_quality_clean(con):
    q = sqlstore.run(con, "01_data_quality")[0].set_index("check_name")["value"]
    assert q["rows"] == 20_000
    assert q["crossed books (ask <= bid)"] == 0
    assert q["duplicate timestamps"] == 0


def test_signal_counts_match_python(con, ref):
    _, _, sig = ref
    sql = dict(con.execute("SELECT signal, COUNT(*) FROM book GROUP BY signal").fetchall())
    assert sql == sig.value_counts().to_dict()


def test_routing_mix_matches_python(con, ref):
    _, b, sig = ref
    py = signals.route(sig, b["spread"]).value_counts()
    sql = sqlstore.run(con, "05_routing_mix")[0].set_index("route")["decisions"]
    pd.testing.assert_series_equal(sql.sort_index().astype(int), py.sort_index().astype(int), check_names=False)


def test_deciles_match_python(con, ref):
    _, b, _ = ref
    fwd = labels.forward_return_bps(b["mid"], 40)
    dec = pd.qcut(b["obi_l1"].rank(method="first"), 10, labels=False)
    py = pd.DataFrame({"d": dec, "f": fwd}).dropna().groupby("d")["f"].mean().to_numpy()
    sql = sqlstore.run(con, "03_imbalance_deciles")[0].sort_values("decile")["mean_fwd_10s_bps"].to_numpy()
    assert np.allclose(sql, py, atol=6e-4)


def test_hit_rates_match_python(con, ref):
    _, b, sig = ref
    h = sqlstore.run(con, "04_signal_hit_rates")[0]
    for horizon, k in (("1s", 4), ("10s", 40), ("60s", 240)):
        f = labels.forward_return_bps(b["mid"], k)
        for s, d in (("BUY", 1), ("SELL", -1)):
            x = f[(sig == s) & f.notna() & (f != 0)]
            row = h[(h.horizon == horizon) & (h.signal == s)].iloc[0]
            assert abs(row.hit_rate_when_moved - (np.sign(x) == d).mean()) < 6e-4
