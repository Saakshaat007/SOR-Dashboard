# Data

| File | In git? | Description |
|---|---|---|
| `sample/btcusdt_lob_sample.csv.gz` | ✅ | 20,000 consecutive snapshots (Jan 19, 2023, 13:00–14:23 UTC, ~0.9 MB). Used by tests and CI. |
| `raw/1-09-1-20.csv` | ❌ (1.2 GB) | Full dataset: 3,730,870 snapshots, Jan 9–20, 2023. |

## Schema

One row per order book snapshot, about every 250 ms:

```
<row index>, unix_ms, datetime,
bid_px_1, bid_sz_1, …, bid_px_10, bid_sz_10,
ask_px_1, ask_sz_1, …, ask_px_10, ask_sz_10
```

Prices are in USDT and sizes in BTC. The book is never crossed, levels are strictly ordered, and there are no missing values.
There is one gap longer than a minute (93 s on Jan 11, 18:30 UTC).

## Getting the full dataset

The raw file comes from a public BTCUSDT 10-level limit order book dataset on Kaggle.
Save it as `data/raw/1-09-1-20.csv` and run `make pipeline`. The first run caches it as Parquet in the same folder.
Without the raw file, every script falls back to the bundled sample.
