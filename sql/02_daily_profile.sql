-- 02 · Daily market profile: OHLC of the mid price, spread and tick volatility.
WITH ticks AS (
    SELECT
        CAST(time AS DATE) AS day,
        ts, mid, spread,
        10000 * LN(mid / LAG(mid) OVER (ORDER BY ts)) AS ret_bps
    FROM book
)
SELECT
    day,
    COUNT(*)                                   AS snapshots,
    ARG_MIN(mid, ts)                           AS open,
    MAX(mid)                                   AS high,
    MIN(mid)                                   AS low,
    ARG_MAX(mid, ts)                           AS close,
    ROUND(100 * (ARG_MAX(mid, ts) / ARG_MIN(mid, ts) - 1), 2) AS change_pct,
    ROUND(AVG(spread), 4)                      AS avg_spread,
    ROUND(STDDEV_SAMP(ret_bps), 4)             AS tick_vol_bps
FROM ticks
GROUP BY day
ORDER BY day;
