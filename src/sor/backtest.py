"""A deliberately simple, cost-aware backtest for directional signals.

Rules
-----
* A score > +tau opens a long position; a score < -tau opens a short.
* Each trade is held for exactly ``horizon`` ticks and then closed.
  Trades never overlap: after a trade, the next entry is at least ``horizon`` ticks later.
* Costs: the spread is crossed on entry and on exit (half-spread each way relative to
  mid), plus an optional exchange fee per side in basis points.

This is not a production execution simulator (no queue position, latency or
market impact). It answers one question honestly: is the predicted edge larger
than the cost of acting on it?
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def run(score: np.ndarray, fwd_bps: np.ndarray, spread_bps: np.ndarray, horizon: int,
        tau: float, fee_bps_per_side: float = 0.0, time: np.ndarray | None = None) -> pd.DataFrame:
    score = np.asarray(score, float)
    fwd_bps = np.asarray(fwd_bps, float)
    spread_bps = np.asarray(spread_bps, float)
    n = len(score)
    rows = []
    i = 0
    while i < n - horizon:
        s = score[i]
        if np.isfinite(s) and abs(s) > tau and np.isfinite(fwd_bps[i]):
            side = 1.0 if s > 0 else -1.0
            gross = side * fwd_bps[i]
            cost = 0.5 * spread_bps[i] + 0.5 * spread_bps[i + horizon] + 2 * fee_bps_per_side
            rows.append((i, side, gross, cost, gross - cost))
            i += horizon
        else:
            i += 1
    trades = pd.DataFrame(rows, columns=["i", "side", "gross_bps", "cost_bps", "net_bps"])
    if time is not None and len(trades):
        trades["time"] = np.asarray(time)[trades["i"].to_numpy()]
    return trades


def summary(trades: pd.DataFrame) -> dict:
    if trades.empty:
        return {"trades": 0, "hit_rate": None, "avg_gross_bps": None, "avg_cost_bps": None,
                "avg_net_bps": None, "total_net_bps": 0.0, "t_stat": None}
    g = trades["gross_bps"]
    net = trades["net_bps"]
    t = float(g.mean() / (g.std(ddof=1) / np.sqrt(len(g)))) if len(g) > 1 and g.std() > 0 else None
    return {
        "trades": int(len(trades)),
        "long_share": float((trades["side"] > 0).mean()),
        "hit_rate": float((g > 0).mean()),
        "avg_gross_bps": float(g.mean()),
        "avg_cost_bps": float(trades["cost_bps"].mean()),
        "avg_net_bps": float(net.mean()),
        "total_net_bps": float(net.sum()),
        "t_stat": t,
        "breakeven_fee_bps_per_side": float(net.mean() / 2) if net.mean() > 0 else 0.0,
    }
