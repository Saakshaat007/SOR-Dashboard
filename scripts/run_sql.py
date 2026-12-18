"""Run the SQL analytics layer and cross-check it against the Python pipeline.

Usage
-----
    python scripts/run_sql.py            # full 3.7M-row dataset (Parquet cache)
    python scripts/run_sql.py --sample   # bundled 20k-row sample

Outputs: reports/sql/<query>.csv and reports/sql/README.md (results + validation table);
--sample writes to reports/sql/sample/ instead.
Exits with an error if SQL and Python disagree.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sor import config, data, features, labels, signals, sqlstore  # noqa: E402

TOL = 1e-6


def python_reference(df: pd.DataFrame) -> dict:
    """The same statistics computed with pandas (the pipeline's code path)."""
    basics = features.book_basics(df)
    sig = signals.rule_signal(basics["obi_l1"], basics["obi_l10"])
    fwd10 = labels.forward_return_bps(basics["mid"], 40)
    fwd1 = labels.forward_return_bps(basics["mid"], 4)
    dec = pd.qcut(basics["obi_l1"].rank(method="first"), 10, labels=False)
    t = pd.DataFrame({"d": dec, "f": fwd10}).dropna().groupby("d")["f"].mean()
    buy1 = fwd1[(sig == "BUY") & fwd1.notna() & (fwd1 != 0)]
    return {
        "rows": float(len(df)),
        "BUY signals": float((sig == "BUY").sum()),
        "SELL signals": float((sig == "SELL").sum()),
        "decile 1 mean fwd 10 s (bps)": float(t.iloc[0]),
        "decile 10 mean fwd 10 s (bps)": float(t.iloc[-1]),
        "BUY hit rate at 1 s (when moved)": float((buy1 > 0).mean()),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true")
    args = ap.parse_args()

    con = sqlstore.connect(use_sample=args.sample)
    out = config.REPORTS / "sql" / ("sample" if args.sample else "")
    out.mkdir(parents=True, exist_ok=True)

    results = {}
    for name in sqlstore.queries():
        df, secs = sqlstore.run(con, name)
        results[name] = (df, secs)
        df.to_csv(out / f"{name}.csv", index=False)
        print(f"{name:<24} {len(df):>4} rows  {secs:6.2f} s")

    # ---- cross-check: SQL vs pandas on identical data ------------------------------
    sql = {}
    q1 = results["01_data_quality"][0].set_index("check_name")["value"]
    sql["rows"] = float(q1["rows"])
    sig_counts = con.execute("SELECT signal, COUNT(*) FROM book GROUP BY signal").fetchall()
    sig_counts = dict(sig_counts)
    sql["BUY signals"] = float(sig_counts.get("BUY", 0))
    sql["SELL signals"] = float(sig_counts.get("SELL", 0))
    d = results["03_imbalance_deciles"][0]
    sql["decile 1 mean fwd 10 s (bps)"] = float(d.loc[d.decile == 1, "mean_fwd_10s_bps"].iloc[0])
    sql["decile 10 mean fwd 10 s (bps)"] = float(d.loc[d.decile == 10, "mean_fwd_10s_bps"].iloc[0])
    h = results["04_signal_hit_rates"][0]
    sql["BUY hit rate at 1 s (when moved)"] = float(h[(h.horizon == "1s") & (h.signal == "BUY")]["hit_rate_when_moved"].iloc[0])

    df = data.load(prefer_raw=not args.sample)
    ref = python_reference(df)
    checks = []
    for k, v in ref.items():
        # SQL rounds its outputs to 4 decimals; allow for that and for NTILE vs qcut tie handling
        tol = 0 if k in ("rows", "BUY signals", "SELL signals") else 6e-4
        diff = abs(sql[k] - v)
        checks.append({"metric": k, "sql": sql[k], "python": v, "diff": diff, "ok": diff <= tol + TOL})
    report = sqlstore.write_report(results, checks, out, "sample" if args.sample else "full")
    for c in checks:
        print(f"  {'OK ' if c['ok'] else 'BAD'} {c['metric']:<34} sql={c['sql']:.4f} python={c['python']:.4f}")
    print(f"report -> {report}")
    if not all(c["ok"] for c in checks):
        sys.exit("SQL and Python results disagree")


if __name__ == "__main__":
    main()
