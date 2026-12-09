-- What the free fit screen was worth, in credits.
--
-- Fit scoring costs nothing. Revealing a contact costs a credit. Before the
-- screen ran first, most of the money went to people who were never going to
-- qualify. This compares the two regimes on the metric that matters:
-- credits spent per usable lead, not reveals per dollar.
SELECT
    CASE WHEN screened_first THEN 'screened before reveal'
         ELSE 'revealed without screen' END                     AS regime,
    count(*)                                                     AS reveals,
    count(*) FILTER (WHERE was_on_target)                        AS on_target,
    ROUND(CAST(100.0 * count(*) FILTER (WHERE NOT was_on_target)
               / count(*) AS NUMERIC), 1)                        AS off_target_pct,
    sum(credits_spent)                                           AS credits,
    ROUND(CAST(sum(credits_spent)
               / NULLIF(count(*) FILTER (WHERE was_on_target), 0)
               AS NUMERIC), 2)                                   AS credits_per_usable_lead
FROM enrichment_event
WHERE was_revealed
GROUP BY screened_first
ORDER BY screened_first;
