"""Project-wide constants. Change them here, and every script and notebook follows."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_CSV = ROOT / "data" / "raw" / "1-09-1-20.csv"
SAMPLE_CSV = ROOT / "data" / "sample" / "btcusdt_lob_sample.csv.gz"
CACHE_PARQUET = ROOT / "data" / "raw" / "lob.parquet"
DOCS_DATA = ROOT / "docs" / "data"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"

SYMBOL = "BTCUSDT"
LEVELS = 10                 # depth levels on each side of the book
TICK_SIZE = 0.10            # minimum price increment (USDT)
SNAPSHOT_MS = 250           # median spacing between snapshots

# ---- Rule-based dashboard signal (the original SOR logic) ----------------
IMBALANCE_THRESHOLD = 0.30  # BUY if L1 imbalance > +0.3 and 10-level volume imbalance > 0
TIGHT_SPREAD = 0.15         # spread at or below this is "tight" (in USDT; 1 tick = 0.10)
WIDE_SPREAD = 1.00          # above this is "extreme"

# ---- Supervised learning target ------------------------------------------
HORIZON = 40                # ticks ahead (40 x 250 ms = 10 seconds)
LABEL_THRESHOLD_BPS = 2.0   # |forward return| above this counts as a move
CLASS_NAMES = ["Sell", "Hold", "Buy"]   # label 0 / 1 / 2

# ---- Chronological split (UTC dates, inclusive) --------------------------
TRAIN_END = "2023-01-16"    # Jan 9  - Jan 16 -> train
VAL_END = "2023-01-18"      # Jan 17 - Jan 18 -> validation
#                             Jan 19 - Jan 20 -> test (never touched while tuning)
TRAIN_STRIDE = 4            # keep 1 row per second for training (reduces autocorrelation)

RANDOM_STATE = 42
