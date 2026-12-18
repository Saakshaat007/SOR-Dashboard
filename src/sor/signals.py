"""Rule-based signal, Market Heat Score and routing engine (the dashboard's decision layer).

This module keeps the decision logic of the original dashboard, written so it
can be tested and evaluated:

* **Signal**: BUY when top-of-book imbalance > +0.3 *and* 10-level volume
  imbalance > 0; SELL when imbalance < -0.3 *and* volume imbalance < 0;
  otherwise NEUTRAL.
* **Market Heat Score**: the two imbalance measures averaged and mapped to
  0-100 (50 = balanced, >50 = buyer pressure).
* **Route**: chosen from the signal and current spread. The route names are
  venue-neutral execution styles, so the logic applies to any order book.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

ROUTES = {
    "aggressive": "Aggressive Taker",
    "passive": "Passive Maker",
    "liquidity": "Liquidity-Seeking Sweep",
    "split": "Split Order (TWAP)",
    "standby": "Low-Latency Standby",
}

ROUTE_RATIONALE = {
    "Aggressive Taker": "Buyers dominate and the spread is tight: cross the spread now before the price moves up.",
    "Passive Maker": "Sellers dominate and the spread is tight: rest a limit order at the touch and let the flow come to you.",
    "Liquidity-Seeking Sweep": "Buy pressure but a wide spread: sweep several levels to secure size without chasing a single price.",
    "Split Order (TWAP)": "Sell pressure with a wide spread: slice the order over time to limit market impact.",
    "Low-Latency Standby": "The book is balanced: wait on a fast path and act when a clear signal appears.",
}


def heat_score(obi_l1: pd.Series, obi_l10: pd.Series) -> pd.Series:
    """Market Heat Score in [0, 100]: ((L1 imbalance + L10 imbalance)/2 + 1) x 50."""
    return (((obi_l1 + obi_l10) / 2 + 1) * 50).clip(0, 100)


def rule_signal(obi_l1: pd.Series, obi_l10: pd.Series,
                threshold: float = config.IMBALANCE_THRESHOLD) -> pd.Series:
    buy = (obi_l1 > threshold) & (obi_l10 > 0)
    sell = (obi_l1 < -threshold) & (obi_l10 < 0)
    return pd.Series(np.select([buy, sell], ["BUY", "SELL"], "NEUTRAL"), index=obi_l1.index)


def spread_condition(spread: pd.Series) -> pd.Series:
    return pd.Series(
        np.select([spread <= config.TIGHT_SPREAD, spread <= config.WIDE_SPREAD], ["TIGHT", "WIDE"], "EXTREME"),
        index=spread.index,
    )


def route(signal: pd.Series, spread: pd.Series) -> pd.Series:
    tight = spread <= config.TIGHT_SPREAD
    choices = [
        (signal == "BUY") & tight,
        (signal == "BUY") & ~tight,
        (signal == "SELL") & tight,
        (signal == "SELL") & ~tight,
    ]
    values = [ROUTES["aggressive"], ROUTES["liquidity"], ROUTES["passive"], ROUTES["split"]]
    return pd.Series(np.select(choices, values, ROUTES["standby"]), index=signal.index)


def decision_frame(basics: pd.DataFrame) -> pd.DataFrame:
    """Add signal, heat, route and spread condition to the output of ``features.book_basics``."""
    out = pd.DataFrame(index=basics.index)
    out["heat"] = heat_score(basics["obi_l1"], basics["obi_l10"])
    out["signal"] = rule_signal(basics["obi_l1"], basics["obi_l10"])
    out["route"] = route(out["signal"], basics["spread"])
    out["spread_condition"] = spread_condition(basics["spread"])
    return out


def signal_to_class(signal: pd.Series) -> pd.Series:
    """Map BUY / NEUTRAL / SELL to the model label space (2 / 1 / 0)."""
    return signal.map({"SELL": 0, "NEUTRAL": 1, "BUY": 2}).astype("int8")
