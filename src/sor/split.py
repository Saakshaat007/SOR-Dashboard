"""Chronological split with a purge gap.

Labels look ``horizon`` ticks into the future, so the last ``horizon`` rows
before each boundary are dropped. Otherwise a training label would be computed
from prices that fall inside the validation or test window (look-ahead leakage).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config


def chronological_split(time: pd.Series, horizon: int = config.HORIZON,
                        train_end: str = config.TRAIN_END, val_end: str = config.VAL_END) -> pd.Series:
    """Return a Series of 'train' / 'val' / 'test' / 'purge' aligned with ``time``."""
    day = time.dt.normalize()
    part = np.where(day <= pd.Timestamp(train_end), "train",
                    np.where(day <= pd.Timestamp(val_end), "val", "test")).astype(object)
    # purge the last `horizon` rows of train and of val
    for name in ("train", "val"):
        idx = np.flatnonzero(part == name)
        if len(idx):
            part[idx[-horizon:]] = "purge"
    return pd.Series(part, index=time.index, name="split")
