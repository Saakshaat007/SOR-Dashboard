"""End-to-end pipeline: data -> features -> signal research -> models -> backtest -> dashboard data.

Usage
-----
    python scripts/run_pipeline.py            # full 3.7M-row dataset (data/raw/1-09-1-20.csv)
    python scripts/run_pipeline.py --sample   # bundled sample, finishes in seconds (used in CI)

Outputs
-------
    docs/data/analytics.json   everything the dashboard's analysis tabs display
    docs/data/replay.json      a contiguous slice of the test period for the live replay
    reports/metrics.json       model metrics, backtest results and run metadata
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sor import backtest, config, data, features, labels, models, signals, split  # noqa: E402

HORIZONS = {"1s": 4, "5s": 20, "10s": 40, "30s": 120, "60s": 240}


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def r(x, n=4):
    """Round floats for compact JSON."""
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return None
    return round(float(x), n)


# --------------------------------------------------------------------------- research
def signal_research(dec: pd.DataFrame, fwd: dict[str, pd.Series], basics: pd.DataFrame) -> dict:
    """How well does the rule-based dashboard signal anticipate the next move?"""
    by_horizon = []
    for name, f in fwd.items():
        for sig in ("BUY", "SELL", "NEUTRAL"):
            m = (dec["signal"] == sig) & f.notna()
            x = f[m]
            direction = 1 if sig == "BUY" else -1 if sig == "SELL" else 0
            hit = float((np.sign(x) == direction).mean()) if direction else None
            moved = x[x != 0]
            hit_moved = float((np.sign(moved) == direction).mean()) if direction and len(moved) else None
            by_horizon.append({
                "horizon": name, "signal": sig, "count": int(m.sum()),
                "mean_bps": r(x.mean()), "median_bps": r(x.median()),
                "hit_rate": r(hit), "hit_rate_when_moved": r(hit_moved),
                "t_stat": r(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 1 else None,
            })

    f10 = fwd["10s"]
    deciles = pd.qcut(basics["obi_l1"].rank(method="first"), 10, labels=False)
    dec_tab = (pd.DataFrame({"d": deciles, "obi": basics["obi_l1"], "fwd": f10})
               .dropna().groupby("d").agg(obi=("obi", "mean"), fwd=("fwd", "mean"),
                                          up=("fwd", lambda s: (s > 0).mean()),
                                          down=("fwd", lambda s: (s < 0).mean())))
    heat_bins = pd.cut(dec["heat"], bins=np.arange(0, 101, 10), include_lowest=True)
    heat_tab = (pd.DataFrame({"b": heat_bins, "fwd": f10}).dropna()
                .groupby("b", observed=True)["fwd"].agg(["mean", "count"]))

    thr_rows = []
    for thr in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
        s = signals.rule_signal(basics["obi_l1"], basics["obi_l10"], threshold=thr)
        b = f10[(s == "BUY")].dropna()
        se = f10[(s == "SELL")].dropna()
        thr_rows.append({"threshold": thr, "signal_share": r(((s != "NEUTRAL").mean())),
                         "buy_mean_bps": r(b.mean()), "sell_mean_bps": r(se.mean()),
                         "edge_bps": r((b.sum() - se.sum()) / max(len(b) + len(se), 1)),
                         "hit_rate": r((np.concatenate([np.sign(b), -np.sign(se)]) > 0).mean())})

    return {
        "by_horizon": by_horizon,
        "imbalance_deciles": [{"decile": int(k) + 1, "obi": r(v.obi), "fwd_bps": r(v.fwd),
                               "p_up": r(v.up), "p_down": r(v.down)} for k, v in dec_tab.iterrows()],
        "heat_bins": [{"bin": f"{int(iv.left) if iv.left > 0 else 0}-{int(iv.right)}", "fwd_bps": r(v["mean"]),
                       "count": int(v["count"])} for iv, v in heat_tab.iterrows()],
        "threshold_sweep": thr_rows,
        "signal_mix": {k: int(v) for k, v in dec["signal"].value_counts().items()},
        "route_mix": {k: int(v) for k, v in dec["route"].value_counts().items()},
        "spread_condition_mix": {k: int(v) for k, v in dec["spread_condition"].value_counts().items()},
    }


# --------------------------------------------------------------------------- modelling
def choose_tau(score, fwd, spread_bps, horizon, grid, min_trades):
    best = None
    for tau in grid:
        s = backtest.summary(backtest.run(score, fwd, spread_bps, horizon, tau))
        if s["trades"] >= min_trades and (best is None or s["avg_net_bps"] > best[1]["avg_net_bps"]):
            best = (tau, s)
    return best[0] if best else grid[0]


def equity_curve(trades: pd.DataFrame, points: int = 300) -> list:
    if trades.empty:
        return []
    cum = trades["net_bps"].cumsum().to_numpy()
    idx = np.unique(np.linspace(0, len(cum) - 1, min(points, len(cum))).astype(int))
    t = pd.to_datetime(trades["time"].to_numpy()[idx])
    return [[ti.strftime("%m-%d %H:%M"), r(c, 2)] for ti, c in zip(t, cum[idx])]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="use the bundled sample instead of the raw file")
    args = ap.parse_args()
    t0 = time.time()

    df = data.load(prefer_raw=not args.sample)
    log(f"loaded {len(df):,} snapshots ({df['time'].iloc[0]} -> {df['time'].iloc[-1]})")

    basics = features.book_basics(df)
    dec = signals.decision_frame(basics)
    X_all = features.build_features(df)
    feat_names = list(X_all.columns)
    fwd = {k: labels.forward_return_bps(basics["mid"], h) for k, h in HORIZONS.items()}
    fwd_h = labels.forward_return_bps(basics["mid"], config.HORIZON)
    y_all = labels.make_labels(fwd_h)
    spread_bps = (basics["spread"] / basics["mid"] * 1e4).to_numpy()
    log(f"built {len(feat_names)} features")

    # ---- data profile -----------------------------------------------------------
    mid = basics["mid"]
    daily = (pd.DataFrame({"day": df["time"].dt.date, "mid": mid, "spread": basics["spread"],
                           "r": np.log(mid).diff() * 1e4})
             .groupby("day").agg(snapshots=("mid", "size"), open=("mid", "first"), close=("mid", "last"),
                                 high=("mid", "max"), low=("mid", "min"), avg_spread=("spread", "mean"),
                                 vol_bps=("r", "std")))
    price_5m = mid.groupby(df["time"].dt.floor("5min")).last()
    profile = {
        "symbol": config.SYMBOL, "rows": int(len(df)), "levels": config.LEVELS,
        "start": str(df["time"].iloc[0]), "end": str(df["time"].iloc[-1]),
        "median_interval_ms": int(np.median(np.diff(df["ts"].to_numpy()))),
        "first_mid": r(mid.iloc[0], 2), "last_mid": r(mid.iloc[-1], 2),
        "min_mid": r(mid.min(), 2), "max_mid": r(mid.max(), 2),
        "return_pct": r((mid.iloc[-1] / mid.iloc[0] - 1) * 100, 2),
        "one_tick_spread_share": r((basics["spread"] <= config.TICK_SIZE + 1e-9).mean()),
        "median_spread_bps": r(np.median(spread_bps)),
        "missing_values": int(df.isna().sum().sum()),
        "daily": [{"day": str(d), **{k: r(v, 2) for k, v in row.items()}} for d, row in daily.iterrows()],
        "price_5m": [[t.strftime("%Y-%m-%d %H:%M"), r(v, 2)] for t, v in price_5m.items()],
    }

    research = signal_research(dec, fwd, basics)
    log("signal research done")

    # ---- split ------------------------------------------------------------------
    part = split.chronological_split(df["time"])
    valid = X_all.notna().all(axis=1) & y_all.notna()
    idx = {p: np.flatnonzero((part == p).to_numpy() & valid.to_numpy()) for p in ("train", "val", "test")}
    stride = 1 if args.sample else config.TRAIN_STRIDE
    tr = idx["train"][::stride]
    va = idx["val"][::stride]
    te = idx["test"]
    if args.sample:  # the sample spans < 1 day: fall back to a 60/20/20 time split
        n = int(valid.sum())
        ordered = np.flatnonzero(valid.to_numpy())
        a, b = int(n * 0.6), int(n * 0.8)
        tr, va, te = ordered[:a - config.HORIZON], ordered[a:b - config.HORIZON], ordered[b:]
    X_tr, y_tr = X_all.iloc[tr], y_all.iloc[tr].astype(int).to_numpy()
    X_va, y_va = X_all.iloc[va], y_all.iloc[va].astype(int).to_numpy()
    X_te, y_te = X_all.iloc[te], y_all.iloc[te].astype(int).to_numpy()
    log(f"split: train {len(tr):,} | val {len(va):,} | test {len(te):,}")

    # ---- models -----------------------------------------------------------------
    results, probas, fitted = {}, {}, {}
    rule_cls = signals.signal_to_class(dec["signal"]).to_numpy()

    results["Majority class (always Hold)"] = models.evaluate(y_te, np.ones_like(y_te))
    results["Rule-based signal (dashboard)"] = models.evaluate(y_te, rule_cls[te])

    trainers = {
        "Logistic Regression": lambda: models.train_logistic(X_tr, y_tr),
        "LightGBM": lambda: models.train_lightgbm(X_tr, y_tr, X_va, y_va),
        "XGBoost": lambda: models.train_xgboost(X_tr, y_tr, X_va, y_va),
    }
    for name, fn in trainers.items():
        t = time.time()
        m = fn()
        fitted[name] = m
        p_te = m.predict_proba(X_te)
        probas[name] = {"test": p_te, "val": m.predict_proba(X_va)}
        results[name] = models.evaluate(y_te, p_te.argmax(1), p_te)
        results[name]["train_seconds"] = round(time.time() - t, 1)
        log(f"{name}: macro F1 {results[name]['macro_f1']:.3f}, bal acc {results[name]['balanced_accuracy']:.3f}")

    # pick the production model on VALIDATION macro F1 (the test set stays untouched)
    val_f1 = {n: models.evaluate(y_va, probas[n]["val"].argmax(1))["macro_f1"] for n in trainers}
    best_name = max(val_f1, key=val_f1.get)
    best = fitted[best_name]
    log(f"selected on validation: {best_name}")

    # ---- feature importance ------------------------------------------------------
    tree_name = best_name if best_name != "Logistic Regression" else "LightGBM"
    imp = models.importance_frame(fitted[tree_name], feat_names)
    imp["group"] = imp["feature"].map(features.feature_group)

    from sklearn.inspection import permutation_importance
    rng = np.random.default_rng(config.RANDOM_STATE)
    sub = rng.choice(len(te), size=min(40_000, len(te)), replace=False)
    perm = permutation_importance(fitted[tree_name], X_te.iloc[sub], y_te[sub], scoring="balanced_accuracy",
                                  n_repeats=3, random_state=config.RANDOM_STATE, n_jobs=1)
    perm_df = (pd.DataFrame({"feature": feat_names, "drop": perm.importances_mean})
               .sort_values("drop", ascending=False))
    log("feature importance done")

    # ---- backtest (tau chosen on validation, applied once to test) ------------------
    bt = {}
    grid = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
    min_trades = 50 if args.sample else 500
    for name in trainers:
        pv, pt = probas[name]["val"], probas[name]["test"]
        tau = choose_tau(pv[:, 2] - pv[:, 0], fwd_h.to_numpy()[va], spread_bps[va], config.HORIZON // stride,
                         grid, min_trades)
        trades = backtest.run(pt[:, 2] - pt[:, 0], fwd_h.to_numpy()[te], spread_bps[te], config.HORIZON, tau,
                              time=df["time"].to_numpy()[te])
        bt[name] = {"tau": tau, **backtest.summary(trades), "equity": equity_curve(trades),
                    "fee_sensitivity": [{"fee_bps": fee, "avg_net_bps": r(backtest.summary(
                        backtest.run(pt[:, 2] - pt[:, 0], fwd_h.to_numpy()[te], spread_bps[te], config.HORIZON,
                                     tau, fee_bps_per_side=fee))["avg_net_bps"])} for fee in (0, 0.5, 1, 2, 5)]}
    rule_score = np.where(dec["signal"] == "BUY", 1.0, np.where(dec["signal"] == "SELL", -1.0, 0.0))
    trades = backtest.run(rule_score[te], fwd_h.to_numpy()[te], spread_bps[te], config.HORIZON, 0.5,
                          time=df["time"].to_numpy()[te])
    bt["Rule-based signal (dashboard)"] = {"tau": 0.5, **backtest.summary(trades), "equity": equity_curve(trades)}
    for k in bt:
        bt[k] = {kk: (r(v) if isinstance(v, float) else v) for kk, v in bt[k].items()}
    log("backtest done")

    # ---- calibration of the selected model ----------------------------------------
    p_best = probas[best_name]["test"]
    conf = p_best.max(1)
    correct = p_best.argmax(1) == y_te
    bins = np.linspace(1 / 3, 1, 9)
    cal = []
    for lo, hi in zip(bins[:-1], bins[1:]):
        m = (conf >= lo) & (conf < hi)
        if m.sum() >= 50:
            cal.append({"confidence": r((lo + hi) / 2, 3), "accuracy": r(correct[m].mean()), "count": int(m.sum())})

    # ---- replay slice for the dashboard -------------------------------------------
    test_rows = np.flatnonzero((part == "test").to_numpy())
    start_ts = pd.Timestamp(df["time"].iloc[test_rows[0]].date()) + pd.Timedelta(hours=14)
    s0 = test_rows[np.searchsorted(df["time"].to_numpy()[test_rows], start_ts.to_datetime64())] \
        if not args.sample else test_rows[0]
    rows = np.arange(s0, min(s0 + 3000 * 4, len(df)), 4)
    rows = rows[np.isfinite(fwd_h.to_numpy()[rows]) & valid.to_numpy()[rows]]
    P = best.predict_proba(X_all.iloc[rows])
    replay = {
        "model": best_name, "horizon_s": config.HORIZON * config.SNAPSHOT_MS / 1000,
        "label_threshold_bps": config.LABEL_THRESHOLD_BPS,
        "fields": ["t", "mid", "spread", "obi1", "obi10", "heat", "signal", "route", "cond",
                   "p_sell", "p_hold", "p_buy", "fwd_bps", "bids", "asks"],
        "frames": [],
    }
    for k, i in enumerate(rows):
        replay["frames"].append([
            df["time"].iloc[i].strftime("%Y-%m-%d %H:%M:%S"),
            r(basics["mid"].iloc[i], 2), r(basics["spread"].iloc[i], 2),
            r(basics["obi_l1"].iloc[i], 3), r(basics["obi_l10"].iloc[i], 3), r(dec["heat"].iloc[i], 1),
            dec["signal"].iloc[i], dec["route"].iloc[i], dec["spread_condition"].iloc[i],
            r(P[k, 0], 3), r(P[k, 1], 3), r(P[k, 2], 3), r(fwd_h.iloc[i], 2),
            [[r(df[f"bid_px_{j}"].iloc[i], 1), r(df[f"bid_sz_{j}"].iloc[i], 3)] for j in range(1, 6)],
            [[r(df[f"ask_px_{j}"].iloc[i], 1), r(df[f"ask_sz_{j}"].iloc[i], 3)] for j in range(1, 6)],
        ])

    # ---- assemble -------------------------------------------------------------------
    def clean(res):
        return {k: (r(v) if isinstance(v, float) else v) for k, v in res.items()}

    leaderboard = sorted(
        [{"model": n, **{k: r(v[k]) for k in ("accuracy", "balanced_accuracy", "macro_f1", "weighted_f1")},
          "log_loss": r(v.get("log_loss")), "directional_precision": r(v.get("directional_precision")),
          "directional_calls": v.get("directional_calls"), "train_seconds": v.get("train_seconds")}
         for n, v in results.items()], key=lambda d: -d["macro_f1"])

    analytics = {
        "generated": time.strftime("%Y-%m-%d %H:%M"),
        "mode": "sample" if args.sample else "full",
        "config": {"horizon_ticks": config.HORIZON, "horizon_s": config.HORIZON * config.SNAPSHOT_MS / 1000,
                   "label_threshold_bps": config.LABEL_THRESHOLD_BPS, "imbalance_threshold": config.IMBALANCE_THRESHOLD,
                   "train_end": config.TRAIN_END, "val_end": config.VAL_END, "train_stride": stride,
                   "n_features": len(feat_names)},
        "profile": profile,
        "research": research,
        "labels": {"distribution": labels.label_distribution(fwd_h).round(4).to_dict("records"),
                   "split_sizes": {"train": int(len(tr)), "val": int(len(va)), "test": int(len(te))},
                   "test_class_share": {config.CLASS_NAMES[k]: r((y_te == k).mean()) for k in range(3)}},
        "models": {"selected": best_name, "selected_by": "validation macro F1",
                   "val_macro_f1": {k: r(v) for k, v in val_f1.items()},
                   "leaderboard": leaderboard,
                   "details": {n: clean(v) for n, v in results.items()},
                   "calibration": cal},
        "importance": {"model": tree_name,
                       "gain": [{"feature": a, "importance": r(b), "group": c}
                                for a, b, c in imp[["feature", "importance", "group"]].itertuples(index=False)],
                       "permutation": [{"feature": a, "drop": r(b)} for a, b in perm_df.itertuples(index=False)]},
        "backtest": bt,
        "routes": signals.ROUTE_RATIONALE,
        "runtime_s": round(time.time() - t0, 1),
    }

    config.DOCS_DATA.mkdir(parents=True, exist_ok=True)
    config.REPORTS.mkdir(parents=True, exist_ok=True)
    suffix = "" if not args.sample else ".sample"
    (config.DOCS_DATA / f"analytics{suffix}.json").write_text(json.dumps(analytics, separators=(",", ":")))
    (config.DOCS_DATA / f"replay{suffix}.json").write_text(json.dumps(replay, separators=(",", ":")))
    (config.REPORTS / f"metrics{suffix}.json").write_text(json.dumps(
        {k: analytics[k] for k in ("generated", "mode", "config", "labels", "backtest", "runtime_s")}
        | {"models": {k: v for k, v in analytics["models"].items()}}, indent=2))
    log(f"done in {time.time() - t0:.0f}s -> {config.DOCS_DATA}")


if __name__ == "__main__":
    main()
