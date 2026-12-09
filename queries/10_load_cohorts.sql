-- Reply rate by the week a lead was loaded, with the running program total.
--
-- Cohorting by load week rather than reply week is what stops a good week of
-- replies from flattering loads that were made months earlier. The window
-- functions give the running position and the week-over-week delta in one pass.
WITH weekly AS (
    SELECT
        CAST(date_trunc('week', l.loaded_on) AS DATE)   AS load_week,
        count(DISTINCT l.ledger_id)                     AS loads,
        count(DISTINCT r.reply_id)                      AS replies
    FROM ledger l
    LEFT JOIN reply r
           ON r.person_id = l.person_id
          AND r.campaign_id = l.campaign_id
    GROUP BY CAST(date_trunc('week', l.loaded_on) AS DATE)
),
rated AS (
    SELECT
        load_week, loads, replies,
        ROUND(CAST(100.0 * replies / NULLIF(loads, 0) AS NUMERIC), 3) AS reply_rate_pct,
        sum(loads)   OVER (ORDER BY load_week) AS cumulative_loads,
        sum(replies) OVER (ORDER BY load_week) AS cumulative_replies
    FROM weekly
)
SELECT
    load_week, loads, replies, reply_rate_pct,
    cumulative_loads, cumulative_replies,
    reply_rate_pct - LAG(reply_rate_pct) OVER (ORDER BY load_week) AS wow_change
FROM rated
ORDER BY load_week;
