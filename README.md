<div align="center">

# 📈 Smart Order Routing Analytics

### From limit order book imbalance to routing decisions: a full data science pipeline on 3.7M BTCUSDT snapshots

[![Live dashboard](https://img.shields.io/badge/▶_Live_dashboard-6366f1?style=for-the-badge)](https://saakshaat007.github.io/SOR-Dashboard/)
[![Notebooks](https://img.shields.io/badge/Notebooks-F37626?style=for-the-badge&logo=jupyter&logoColor=white)](notebooks)
[![CI](https://img.shields.io/github/actions/workflow/status/Saakshaat007/SOR-Dashboard/ci.yml?branch=main&style=for-the-badge&label=tests)](https://github.com/Saakshaat007/SOR-Dashboard/actions/workflows/ci.yml)

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![LightGBM](https://img.shields.io/badge/LightGBM-2E7D32)
![XGBoost](https://img.shields.io/badge/XGBoost-EB5E28)
![Jupyter](https://img.shields.io/badge/Jupyter-F37626?logo=jupyter&logoColor=white)
![Chart.js](https://img.shields.io/badge/Chart.js-FF6384?logo=chartdotjs&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black)
![Power BI](https://img.shields.io/badge/Power_BI-F2C811?logo=powerbi&logoColor=black)

<img src="docs/screenshots/replay.png" alt="Live replay of an out-of-sample trading session" width="100%">

</div>

---

## TL;DR

A **smart order router** decides *how* to execute a trade: cross the spread now, rest a passive order, or split it over time.
This project builds that decision layer on real order book data and then asks the data science questions behind it:
**is the signal real, can machine learning improve on it, and does any edge survive trading costs?**

| | Result (out-of-sample unless noted) |
|---|---|
| 📦 **Data** | 3,730,870 snapshots · 10 levels per side · every 250 ms · Jan 9–20, 2023 · validated (0 missing, 0 crossed books) |
| 🔎 **Signal research** | When the price moved within 1 s of a rule signal, it moved the signalled way **82%** of the time (all 3.7M snapshots) |
| 🤖 **Best model** | Logistic Regression · **macro F1 0.458** vs 0.295 for always-Hold and 0.272 for the rule, on 605k unseen snapshots |
| 🎯 **Directional precision** | **24.7%** of Buy/Sell calls hit a >2 bps move: **2.4×** the 10.3% base rate |
| 💰 **Backtest** | +1.3 bps gross per trade, 67.5% hit rate; break-even at **~0.6 bps fee per side** → the edge only survives maker-level fees |
| 🧪 **Leakage check** | A random split with price-level features roughly **doubles** macro F1 versus a time split with the *same* features (0.41 vs 0.22) |

---

## ✨ What's inside

<table>
<tr>
<td width="50%" valign="top">

### 🖥️ Interactive dashboard ([open it](https://saakshaat007.github.io/SOR-Dashboard/))
- **Live Replay** of a held-out session: signal, **Market Heat** gauge, order book ladder, routing decision with rationale
- **Model view** side by side with the rule engine, plus a **scorecard** that grades every call only after its 10 s outcome is known (no look-ahead)
- **Signal Research**, **ML Models** and **Methodology** tabs
- **Excel export** on every panel (SheetJS), so a stakeholder can take any number into their own analysis

</td>
<td width="50%" valign="top">

### 🧠 Reproducible analysis pipeline
- `src/sor/`: a tested Python package covering features, signals, labels, split, models and backtest
- **28 causal microstructure features**: multi-depth & weighted imbalance, order flow imbalance (Cont–Kukanov–Stoikov), microprice, volatility, momentum
- **Chronological train / validation / test** with a purge gap; model chosen on validation
- **Cost-aware backtest** with a fee sensitivity
- `make all` regenerates every number in about a minute

</td>
</tr>
</table>

---

## 📊 Key findings

### 1. Order book imbalance genuinely predicts the next few seconds

<img src="reports/figures/imbalance_deciles.png" width="100%">

Sorting all 3.7M snapshots by top-of-book imbalance produces a clean **monotonic staircase**: the most bid-heavy decile returns **+0.74 bps** over the next 10 s
(price up 66% of the time), the most ask-heavy **−0.68 bps** (down 66%). This is the effect the routing engine exploits.

### 2. The rule signal is accurate, but its edge is short-lived

<img src="reports/figures/signal_horizon.png" width="100%">

The dashboard's rule (BUY when imbalance > +0.3 **and** 10-level depth agrees) is right **82%** of the time at 1 s when the price moves, decaying to ~55% at 60 s.
A threshold sweep shows ±0.6–0.8 gives ~20–35% more edge per signal than ±0.3, at the cost of coverage.

### 3. Machine learning adds a measurable lift on unseen days

<img src="reports/figures/model_leaderboard.png" width="100%">

All models beat both baselines on Jan 19–20, which they never saw. A **regularised logistic regression** matches the gradient-boosted trees and is better calibrated:
early stopping halts LightGBM after ~80 rounds, a sign of low signal-to-noise. The trees trade precision for recall (higher balanced accuracy, lower macro F1).

<img src="reports/figures/feature_importance.png" width="100%">

**Volatility features say *whether* a >2 bps move is coming; imbalance features say *which way*.** That is why a pure imbalance rule struggles on a 3-class target.

### 4. Costs decide everything, which is the case for smart routing

<img src="reports/figures/backtest.png" width="100%">

Non-overlapping 10-second trades on the test period, entry threshold chosen on validation, spread paid both ways.
Every strategy earns ~0.4–1.3 bps gross per trade, but **breaks even at roughly 0.2–0.6 bps of fees per side**, below typical taker fees.
The practical conclusion: the signal's value lies in choosing **passive vs aggressive execution**, which is exactly what a smart order router decides.

---

## 🖼️ Dashboard tour

| Overview | Signal Research | ML Models |
|---|---|---|
| <img src="docs/screenshots/overview.png"> | <img src="docs/screenshots/research.png"> | <img src="docs/screenshots/models.png"> |

---

## 🏗️ Architecture

```mermaid
flowchart LR
    A[("Raw order book<br/>3.7M × 42 cols<br/>1.2 GB CSV")] --> B["sor.data<br/>load · validate · Parquet cache"]
    B --> C["sor.features<br/>28 causal features"]
    B --> D["sor.signals<br/>Signal · Heat · Route"]
    C --> E["sor.labels + sor.split<br/>10 s target · time split · purge"]
    E --> F["sor.models<br/>LogReg · LightGBM · XGBoost"]
    D --> G["Signal research<br/>deciles · horizons · thresholds"]
    F --> H["sor.backtest<br/>cost-aware · fee sensitivity"]
    G & F & H --> I[["docs/data/*.json"]]
    I --> J["Dashboard<br/>HTML · CSS · JS · Chart.js · SheetJS"]
    I --> K["reports/figures + notebooks"]
```

### The routing engine

| Signal | Spread ≤ 0.15 (tight) | Spread > 0.15 (wide) |
|---|---|---|
| **BUY** (imbalance > +0.3, depth > 0) | Aggressive Taker | Liquidity-Seeking Sweep |
| **SELL** (imbalance < −0.3, depth < 0) | Passive Maker | Split Order (TWAP) |
| **HOLD** | Low-Latency Standby | Low-Latency Standby |

**Market Heat Score** = ((top-of-book imbalance + 10-level imbalance) / 2 + 1) × 50, from 0 (sellers) to 100 (buyers).

---

## 🔬 Methodology highlights

- **Target:** Sell / Hold / Buy depending on whether the mid price moves more than ±2 bps over the next 10 s (40 snapshots). Classes: 14% / 72% / 14% overall.
- **No look-ahead anywhere:** features use only past data (a unit test perturbs the future and asserts that past features don't change).
  A 40-tick purge gap separates train, validation and test.
- **Train Jan 9–16 · validate Jan 17–18 · test Jan 19–20.** Hyperparameters and the trading threshold τ are set on validation; the test set is scored once.
- **Class imbalance** is handled with class weights instead of down-sampling.
- **Honest statistics:** consecutive snapshots overlap, so naive t-stats on raw signals are inflated; the backtest uses non-overlapping trades.

> **Lesson learned.** An earlier model built on this dataset during the internship reported **82% accuracy** using a *random* split and price-level features (EMAs, lagged prices).
> [Notebook 02](notebooks/02_models_and_backtest.ipynb) reproduces that setup and shows the score collapsing under a time-based split.
> Fixing the evaluation mattered far more than switching algorithms.

---

## 📁 Project structure

```text
SOR-Dashboard/
├── docs/                      # the dashboard (served by GitHub Pages)
│   ├── index.html · assets/   # HTML/CSS/JS, Chart.js, SheetJS
│   ├── data/                  # analytics.json + replay.json (pipeline output)
│   └── screenshots/
├── src/sor/                   # Python package
│   ├── data.py  features.py  signals.py  labels.py
│   └── split.py  models.py   backtest.py  config.py
├── scripts/
│   ├── run_pipeline.py        # end-to-end: data → research → models → backtest → JSON
│   └── make_figures.py        # README charts
├── notebooks/
│   ├── 01_data_and_signal_research.ipynb
│   └── 02_models_and_backtest.ipynb
├── tests/test_core.py         # 12 unit tests (causality, split, routing, costs, ...)
├── data/sample/               # 20k-row sample (full 1.2 GB file: see data/README.md)
├── reports/                   # metrics.json + figures
└── Makefile · requirements.txt · .github/workflows/ci.yml
```

## 🚀 Quickstart

```bash
git clone https://github.com/Saakshaat007/SOR-Dashboard.git
cd SOR-Dashboard
pip install -r requirements.txt

make sample      # end-to-end run on the bundled 20k-row sample (seconds)
make test        # unit tests
make serve       # dashboard at http://localhost:8000
```

With the full dataset at `data/raw/1-09-1-20.csv` ([details](data/README.md)): `make all` reruns the pipeline, figures, notebooks and tests
(about 2 minutes on a laptop).

---

## 🧰 Skills demonstrated

| Area | Evidence in this repo |
|---|---|
| **Data engineering** | 1.2 GB CSV → validated, typed, Parquet-cached frame; 3.7M rows processed in ~25 s |
| **Feature engineering** | Microstructure features from the literature (OFI, microprice, multi-depth imbalance), all causal and unit-tested |
| **Statistical analysis** | Decile analysis, horizon decay, threshold sensitivity, calibration, and awareness of overlapping-sample bias |
| **Machine learning** | Multiclass classification, class weighting, early stopping, model selection on validation, gain + permutation importance |
| **Evaluation rigour** | Chronological split with purge gap, baselines, leakage experiment, out-of-sample backtest with cost sensitivity |
| **Visualisation & BI** | Interactive 5-tab dashboard (Chart.js), Excel export, publication-quality matplotlib figures, Power BI edition |
| **Engineering practice** | Python package, Makefile, unit tests, CI, reproducible notebooks, documentation |
| **Communication** | Plain-English findings for non-technical readers; every metric traceable to code |

## ⚠️ Limitations & next steps

- 12 days of a single instrument: results are evidence, not proof. Next: more days, more symbols, walk-forward validation.
- The backtest ignores queue position, latency, partial fills and market impact. Next: simulate passive fills to quantify the maker-routing advantage.
- Next: export the model to ONNX for low-latency inference; stream a live order book (WebSocket) into the dashboard.

---

## 📜 Background

I originally built this dashboard during my **2026 internship at Deloitte** (AI & Data), in three iterations driven by stakeholder feedback:
**v1** (core charts and signal logic) → **v2** (redesigned for non-technical users: Market Heat Score, plain-English labels) →
**v3** (routing breakdown, threshold chart, slippage panel, Excel export). A 4-page **Power BI** edition followed.

This repository is the **v4 rebuild**: the same decision logic, re-implemented as a tested Python package, validated on the full 3.7M-row dataset,
extended with machine learning and a cost-aware backtest, and presented as a modern web dashboard. The earlier versions remain in the commit history.

<sub>Data: public BTCUSDT 10-level limit order book snapshots (Jan 2023). Educational project, not investment advice.
No proprietary or client information is included.</sub>
