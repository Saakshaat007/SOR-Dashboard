"""Load the raw 10-level BTCUSDT order book.

The raw file has one row per snapshot (about every 250 ms):
    <index>, unix_ms, datetime, bid_px_1, bid_sz_1, ..., bid_px_10, bid_sz_10,
                                ask_px_1, ask_sz_1, ..., ask_px_10, ask_sz_10
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config

BID_PX = [f"bid_px_{i}" for i in range(1, config.LEVELS + 1)]
BID_SZ = [f"bid_sz_{i}" for i in range(1, config.LEVELS + 1)]
ASK_PX = [f"ask_px_{i}" for i in range(1, config.LEVELS + 1)]
ASK_SZ = [f"ask_sz_{i}" for i in range(1, config.LEVELS + 1)]


def column_names() -> list[str]:
    cols = ["idx", "ts", "datetime"]
    for i in range(1, config.LEVELS + 1):
        cols += [f"bid_px_{i}", f"bid_sz_{i}"]
    for i in range(1, config.LEVELS + 1):
        cols += [f"ask_px_{i}", f"ask_sz_{i}"]
    return cols


def _tidy(df: pd.DataFrame) -> pd.DataFrame:
    df = df.drop(columns=[c for c in ("idx", "datetime") if c in df.columns])
    dtypes = {c: "float64" for c in BID_PX + ASK_PX}
    dtypes.update({c: "float32" for c in BID_SZ + ASK_SZ})
    df = df.astype({"ts": "int64", **dtypes})
    df["time"] = pd.to_datetime(df["ts"], unit="ms")
    df = df.sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
    return df


def load_raw(path: Path | str = config.RAW_CSV, use_cache: bool = True) -> pd.DataFrame:
    """Load the full raw CSV (about 1.2 GB, 3.7M rows), caching it as Parquet."""
    path = Path(path)
    cache = config.CACHE_PARQUET
    if use_cache and cache.exists() and cache.stat().st_mtime >= path.stat().st_mtime:
        return pd.read_parquet(cache)
    df = pd.read_csv(path, engine="pyarrow")
    df.columns = column_names()
    df = _tidy(df)
    if use_cache:
        df.to_parquet(cache, index=False)
    return df


def load_sample(path: Path | str = config.SAMPLE_CSV) -> pd.DataFrame:
    """Load the small bundled sample (same schema as the raw file)."""
    df = pd.read_csv(path)
    df.columns = column_names()
    return _tidy(df)


def load(prefer_raw: bool = True) -> pd.DataFrame:
    """Load the raw data if present, otherwise fall back to the bundled sample."""
    if prefer_raw and config.RAW_CSV.exists():
        return load_raw()
    return load_sample()
