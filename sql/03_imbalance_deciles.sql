-- 03 · Does order book imbalance predict the next 10 seconds?
--      LEAD() looks 40 snapshots (10 s) ahead; NTILE() buckets imbalance into deciles.
WITH fwd AS (
    SELECT
        obi_l1,
        10000 * (LEAD(mid, 40) OVER (ORDER BY ts) / mid - 1)  AS fwd_10s_bps,
        NTILE(10) OVER (ORDER BY obi_l1, ts)                   AS decile
    FROM book
)
SELECT
    decile,
    COUNT(*)                                      AS snapshots,
    ROUND(AVG(obi_l1), 4)                         AS mean_imbalance,
    ROUND(AVG(fwd_10s_bps), 4)                    AS mean_fwd_10s_bps,
    ROUND(AVG(CASE WHEN fwd_10s_bps > 0 THEN 1 ELSE 0 END), 4) AS p_up,
    ROUND(AVG(CASE WHEN fwd_10s_bps < 0 THEN 1 ELSE 0 END), 4) AS p_down
FROM fwd
WHERE fwd_10s_bps IS NOT NULL
GROUP BY decile
ORDER BY decile;
