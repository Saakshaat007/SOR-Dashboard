-- 01 · Data quality audit: completeness, book integrity and sampling regularity.
WITH gaps AS (
    SELECT ts - LAG(ts) OVER (ORDER BY ts) AS gap_ms
    FROM lob
)
SELECT 'rows'                          AS check_name, COUNT(*)::DOUBLE AS value FROM lob
UNION ALL
SELECT 'missing best prices',          COUNT(*) FILTER (WHERE bid_px_1 IS NULL OR ask_px_1 IS NULL) FROM lob
UNION ALL
SELECT 'crossed books (ask <= bid)',   COUNT(*) FILTER (WHERE ask_px_1 <= bid_px_1) FROM lob
UNION ALL
SELECT 'bid levels out of order',      COUNT(*) FILTER (WHERE bid_px_2 > bid_px_1 OR bid_px_10 > bid_px_9) FROM lob
UNION ALL
SELECT 'ask levels out of order',      COUNT(*) FILTER (WHERE ask_px_2 < ask_px_1 OR ask_px_10 < ask_px_9) FROM lob
UNION ALL
SELECT 'duplicate timestamps',         COUNT(*) - COUNT(DISTINCT ts) FROM lob
UNION ALL
SELECT 'median interval (ms)',         MEDIAN(gap_ms) FROM gaps
UNION ALL
SELECT 'p99.9 interval (ms)',          QUANTILE_CONT(gap_ms, 0.999) FROM gaps
UNION ALL
SELECT 'gaps longer than 60 s',        COUNT(*) FILTER (WHERE gap_ms > 60000) FROM gaps;
