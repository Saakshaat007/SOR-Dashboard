"""Smart Order Routing (SOR) analytics on BTCUSDT limit order book data.

Modules
-------
config    project-wide constants (horizon, thresholds, split dates, paths)
data      loading the raw 10-level order book and the bundled sample
features  causal microstructure features (imbalance, OFI, microprice, volatility, ...)
signals   the rule-based signal, Market Heat Score and routing engine used by the dashboard
labels    forward-return labels for supervised learning
split     chronological train / validation / test split with a purge gap
models    model zoo, training and evaluation helpers
backtest  simple, cost-aware evaluation of directional signals
"""

__version__ = "4.0.0"
