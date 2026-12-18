-- 00 · Core view: one row per order book snapshot with the derived quantities
--      every other query builds on. `lob` is the raw 10-level table (registered
--      by scripts/run_sql.py from Parquet or the bundled sample).
CREATE OR REPLACE VIEW book AS
WITH depth AS (
    SELECT
        ts,
        time,
        bid_px_1,
        ask_px_1,
        CAST(bid_sz_1 AS DOUBLE) AS bq1,
        CAST(ask_sz_1 AS DOUBLE) AS aq1,
        CAST(bid_sz_1 + bid_sz_2 + bid_sz_3 + bid_sz_4 + bid_sz_5
           + bid_sz_6 + bid_sz_7 + bid_sz_8 + bid_sz_9 + bid_sz_10 AS DOUBLE) AS bid_vol,
        CAST(ask_sz_1 + ask_sz_2 + ask_sz_3 + ask_sz_4 + ask_sz_5
           + ask_sz_6 + ask_sz_7 + ask_sz_8 + ask_sz_9 + ask_sz_10 AS DOUBLE) AS ask_vol
    FROM lob
)
SELECT
    ts,
    time,
    (bid_px_1 + ask_px_1) / 2                         AS mid,
    ask_px_1 - bid_px_1                               AS spread,
    (bq1 - aq1) / (bq1 + aq1 + 1e-9)                  AS obi_l1,      -- top-of-book imbalance
    (bid_vol - ask_vol) / (bid_vol + ask_vol + 1e-9)  AS obi_l10,     -- 10-level depth imbalance
    CASE
        WHEN (bq1 - aq1) / (bq1 + aq1 + 1e-9) >  0.3 AND bid_vol > ask_vol THEN 'BUY'
        WHEN (bq1 - aq1) / (bq1 + aq1 + 1e-9) < -0.3 AND bid_vol < ask_vol THEN 'SELL'
        ELSE 'NEUTRAL'
    END                                               AS signal
FROM depth;
