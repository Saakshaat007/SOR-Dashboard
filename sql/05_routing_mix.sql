-- 05 · Routing decisions: how often the engine chooses each execution style.
WITH routed AS (
    SELECT
        CASE
            WHEN signal = 'BUY'  AND spread <= 0.15 THEN 'Aggressive Taker'
            WHEN signal = 'BUY'                     THEN 'Liquidity-Seeking Sweep'
            WHEN signal = 'SELL' AND spread <= 0.15 THEN 'Passive Maker'
            WHEN signal = 'SELL'                    THEN 'Split Order (TWAP)'
            ELSE 'Low-Latency Standby'
        END AS route,
        spread
    FROM book
)
SELECT
    route,
    COUNT(*)                                            AS decisions,
    ROUND(COUNT(*) / SUM(COUNT(*)) OVER (), 4)          AS share,
    ROUND(AVG(spread), 4)                               AS avg_spread
FROM routed
GROUP BY route
ORDER BY decisions DESC;
