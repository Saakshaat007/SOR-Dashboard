-- 06 · Intraday pattern: when is the market most active, volatile and imbalanced?
WITH ticks AS (
    SELECT
        HOUR(time)                                                   AS hour_utc,
        spread,
        ABS(obi_l1)                                                  AS abs_imbalance,
        10000 * LN(mid / LAG(mid) OVER (ORDER BY ts))                AS ret_bps
    FROM book
)
SELECT
    hour_utc,
    COUNT(*)                                                         AS snapshots,
    ROUND(AVG(spread), 4)                                            AS avg_spread,
    ROUND(STDDEV_SAMP(ret_bps), 4)                                   AS tick_vol_bps,
    ROUND(AVG(CASE WHEN ret_bps <> 0 THEN 1 ELSE 0 END), 4)          AS share_of_ticks_moving,
    ROUND(AVG(abs_imbalance), 4)                                     AS avg_abs_imbalance,
    RANK() OVER (ORDER BY STDDEV_SAMP(ret_bps) DESC)                 AS volatility_rank
FROM ticks
GROUP BY hour_utc
ORDER BY hour_utc;
