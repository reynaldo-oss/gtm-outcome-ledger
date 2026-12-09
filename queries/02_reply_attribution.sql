-- Can every reply be joined back to the load that caused it?
--
-- A reply with no campaign is not a data error to be cleaned away. It is the
-- measured size of the attribution gap, and it belongs in the output.
WITH joined AS (
    SELECT
        r.reply_id,
        CASE WHEN r.campaign_id IS NOT NULL
              AND l.ledger_id IS NOT NULL THEN 1 ELSE 0 END AS is_traceable
    FROM reply r
    LEFT JOIN ledger l
           ON l.person_id = r.person_id
          AND l.campaign_id = r.campaign_id
)
SELECT
    count(*)                                    AS replies,
    sum(is_traceable)                           AS joined_to_a_load,
    count(*) - sum(is_traceable)                AS orphaned,
    ROUND(CAST(100.0 * sum(is_traceable) / count(*) AS NUMERIC), 1) AS pct_traceable
FROM joined;
