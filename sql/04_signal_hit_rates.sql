-- 04 · How accurate is the dashboard's rule signal at 1 s … 60 s?
--      Forward returns for five horizons, unpivoted, then graded per signal.
WITH fwd AS (
    SELECT
        signal,
        10000 * (LEAD(mid,   4) OVER w / mid - 1) AS h_1s,
        10000 * (LEAD(mid,  20) OVER w / mid - 1) AS h_5s,
        10000 * (LEAD(mid,  40) OVER w / mid - 1) AS h_10s,
        10000 * (LEAD(mid, 120) OVER w / mid - 1) AS h_30s,
        10000 * (LEAD(mid, 240) OVER w / mid - 1) AS h_60s
    FROM book
    WINDOW w AS (ORDER BY ts)
),
long AS (
    UNPIVOT fwd ON h_1s, h_5s, h_10s, h_30s, h_60s INTO NAME horizon VALUE fwd_bps
),
graded AS (
    SELECT
        signal,
        REPLACE(horizon, 'h_', '')                                   AS horizon,
        fwd_bps,
        CASE signal WHEN 'BUY' THEN 1 WHEN 'SELL' THEN -1 ELSE 0 END AS direction
    FROM long
)
SELECT
    horizon,
    signal,
    COUNT(*)                                                         AS signals,
    ROUND(AVG(fwd_bps), 4)                                           AS mean_fwd_bps,
    ROUND(AVG(CASE WHEN SIGN(fwd_bps) = direction THEN 1 ELSE 0 END), 4) AS hit_rate,
    ROUND(AVG(CASE WHEN SIGN(fwd_bps) = direction THEN 1 ELSE 0 END)
              FILTER (WHERE fwd_bps <> 0), 4)                        AS hit_rate_when_moved
FROM graded
WHERE signal <> 'NEUTRAL'
GROUP BY horizon, signal
ORDER BY ARRAY_POSITION(['1s', '5s', '10s', '30s', '60s'], horizon), signal;
