"""Render the static figures used in the README from docs/data/analytics.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sor import config  # noqa: E402

BG, CARD, GRID, TEXT, MUTED = "#0b0f17", "#121a2a", "#22304a", "#e6ebf5", "#8b97ad"
BUY, SELL, HOLD, ACC, CYAN, AMBER, PINK = "#22c55e", "#ef4444", "#94a3b8", "#6366f1", "#06b6d4", "#f59e0b", "#ec4899"
GROUPS = {"Imbalance": ACC, "Order flow": "#8b5cf6", "Price formation": CYAN, "Liquidity": "#14b8a6",
          "Momentum": AMBER, "Volatility & activity": PINK, "Time": HOLD}

plt.rcParams.update({
    "figure.facecolor": BG, "axes.facecolor": CARD, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "text.color": TEXT, "grid.color": GRID, "axes.grid": True,
    "grid.linewidth": 0.6, "font.size": 10.5, "axes.titleweight": "bold", "axes.titlesize": 12.5,
    "axes.titlepad": 12, "legend.frameon": False, "axes.axisbelow": True, "savefig.dpi": 170, "savefig.bbox": "tight",
})


def save(fig, name):
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(config.FIGURES / name, facecolor=BG)
    plt.close(fig)


def main():
    a = json.loads((config.DOCS_DATA / "analytics.json").read_text())

    # 1. imbalance deciles
    dec = a["research"]["imbalance_deciles"]
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    x = np.arange(1, 11)
    v = [d["fwd_bps"] for d in dec]
    ax.bar(x, v, color=[BUY if y >= 0 else SELL for y in v], alpha=.85, width=.7)
    ax2 = ax.twinx()
    ax2.plot(x, [d["p_up"] for d in dec], color=CYAN, marker="o", lw=2, label="P(price up)")
    ax2.plot(x, [d["p_down"] for d in dec], color=AMBER, marker="o", lw=2, label="P(price down)")
    ax2.set_ylim(0, .8); ax2.grid(False); ax2.yaxis.set_major_formatter(lambda y, _: f"{y:.0%}")
    ax.set_xticks(x, [f"D{i}" for i in x])
    ax.set_xlabel("top-of-book imbalance decile (D1 = most ask-heavy, D10 = most bid-heavy)")
    ax.set_ylabel("mean mid-price return next 10 s (bps)")
    ax.set_title("Order book imbalance predicts the next 10 seconds", loc="left")
    ax2.legend(loc="upper left")
    save(fig, "imbalance_deciles.png")

    # 2. model leaderboard
    lb = a["models"]["leaderboard"]
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    names = [m["model"] for m in lb][::-1]
    f1 = [m["macro_f1"] for m in lb][::-1]
    ba = [m["balanced_accuracy"] for m in lb][::-1]
    y = np.arange(len(names))
    ax.barh(y + .18, f1, height=.34, color=ACC, label="macro F1")
    ax.barh(y - .18, ba, height=.34, color=CYAN, label="balanced accuracy")
    for yi, val in zip(y, f1):
        ax.text(val + .005, yi + .18, f"{val:.3f}", va="center", fontsize=9, color=TEXT)
    ax.set_yticks(y, names); ax.set_xlim(0, .62); ax.grid(axis="y", visible=False)
    ax.axvline(1 / 3, color=HOLD, ls="--", lw=1); ax.text(1 / 3 + .004, len(names) - .45, "chance (bal. acc)", color=MUTED, fontsize=8.5)
    ax.set_title(f"Out-of-sample test (Jan 19–20, {a['labels']['split_sizes']['test']:,} snapshots)", loc="left")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.32), ncol=2)
    save(fig, "model_leaderboard.png")

    # 3. feature importance
    imp = a["importance"]["gain"][:15][::-1]
    fig, ax = plt.subplots(figsize=(8.5, 5))
    ax.barh([d["feature"] for d in imp], [d["importance"] for d in imp], color=[GROUPS.get(d["group"], HOLD) for d in imp])
    ax.set_xlabel("share of total gain"); ax.grid(axis="y", visible=False)
    ax.set_title(f"What drives the predictions ({a['importance']['model']})", loc="left")
    for g, c in GROUPS.items():
        ax.bar(0, 0, color=c, label=g)
    ax.legend(loc="lower right", fontsize=8.5)
    for t in ax.get_yticklabels():
        t.set_fontfamily("monospace")
    save(fig, "feature_importance.png")

    # 4. backtest + fee sensitivity
    bt = a["backtest"]
    colors = {"Logistic Regression": CYAN, "LightGBM": ACC, "XGBoost": AMBER, "Rule-based signal (dashboard)": PINK}
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.6, 1]})
    from datetime import datetime
    t0 = min(datetime.strptime("2023-" + d["equity"][0][0], "%Y-%m-%d %H:%M") for d in bt.values())
    for n, d in bt.items():
        eq = d["equity"]
        hrs = [(datetime.strptime("2023-" + e[0], "%Y-%m-%d %H:%M") - t0).total_seconds() / 3600 for e in eq]
        ax.plot(hrs, [e[1] for e in eq], color=colors[n], lw=2.2 if n == a["models"]["selected"] else 1.5,
                label=f"{n} · {d['trades']:,} trades · {d['avg_net_bps']:+.2f} bps/trade")
    ax.set_xlabel("hours into test period"); ax.set_ylabel("cumulative net bps (zero fees)")
    ax.set_title("Backtest on unseen data (spread costs included)", loc="left"); ax.legend(fontsize=8.5)
    fees = [f["fee_bps"] for f in bt[a["models"]["selected"]]["fee_sensitivity"]]
    xs = np.arange(len(fees)); w = .26
    for k, n in enumerate([m for m in bt if "fee_sensitivity" in bt[m]]):
        bx.bar(xs + (k - 1) * w, [f["avg_net_bps"] for f in bt[n]["fee_sensitivity"]], width=w, color=colors[n], label=n)
    bx.axhline(0, color=MUTED, lw=1); bx.set_xticks(xs, [f"{f} bps" for f in fees])
    bx.set_xlabel("exchange fee per side"); bx.set_ylabel("avg net bps per trade")
    bx.set_title("Fees decide profitability", loc="left"); bx.legend(fontsize=8)
    save(fig, "backtest.png")

    # 5. signal hit rate by horizon
    rs = a["research"]["by_horizon"]
    H = ["1s", "5s", "10s", "30s", "60s"]
    get = lambda h, s: next(r for r in rs if r["horizon"] == h and r["signal"] == s)  # noqa: E731
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    xs = np.arange(len(H))
    ax.bar(xs - .18, [get(h, "BUY")["hit_rate_when_moved"] for h in H], .34, color=BUY, alpha=.85, label="BUY signal")
    ax.bar(xs + .18, [get(h, "SELL")["hit_rate_when_moved"] for h in H], .34, color=SELL, alpha=.85, label="SELL signal")
    ax.axhline(.5, color=HOLD, ls="--", lw=1)
    ax.set_xticks(xs, H); ax.set_ylim(.4, .9); ax.yaxis.set_major_formatter(lambda y, _: f"{y:.0%}")
    ax.set_xlabel("horizon"); ax.set_ylabel("price moved the signalled way")
    ax.set_title("Rule signal: strong at 1 s, decaying with horizon", loc="left"); ax.legend()
    save(fig, "signal_horizon.png")
    # 6. intraday pattern from the SQL layer (reports/sql/06_hourly_liquidity.csv)
    import pandas as pd
    hp = config.REPORTS / "sql" / "06_hourly_liquidity.csv"
    if hp.exists():
        h = pd.read_csv(hp)
        fig, ax = plt.subplots(figsize=(10, 3.8))
        ax.bar(h["hour_utc"], h["tick_vol_bps"], color=[PINK if r <= 4 else ACC for r in h["volatility_rank"]], width=.75)
        ax2 = ax.twinx()
        ax2.plot(h["hour_utc"], h["share_of_ticks_moving"], color=CYAN, marker="o", lw=2, label="share of 250 ms ticks where the price moved")
        ax2.set_ylim(0, h["share_of_ticks_moving"].max() * 1.35); ax2.grid(False)
        ax2.yaxis.set_major_formatter(lambda y, _: f"{y:.0%}")
        ax.set_xticks(range(0, 24, 2)); ax.set_xlabel("hour of day (UTC)"); ax.set_ylabel("tick volatility (bps)")
        ax.set_title("Intraday liquidity pattern (computed in SQL with DuckDB, 3.7M rows)", loc="left")
        ax2.legend(loc="upper right")
        save(fig, "hourly_liquidity_sql.png")
    print("figures written to", config.FIGURES)


if __name__ == "__main__":
    main()
