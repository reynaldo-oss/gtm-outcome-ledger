-- How much of the ledger can name where the person came from?
--
-- "Source unknown" is a NULL, never a bucket called 'other'. A bucket hides
-- the gap inside a legitimate-looking category; a NULL forces it into the open.
SELECT
    count(*)                                            AS ledger_rows,
    count(l.source_id)                                  AS source_known,
    count(*) - count(l.source_id)                       AS source_unknown,
    ROUND(CAST(100.0 * count(l.source_id) / count(*) AS NUMERIC), 1) AS pct_known
FROM ledger l;
