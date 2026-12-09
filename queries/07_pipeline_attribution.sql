-- Growth-sourced pipeline, split by how strong the evidence actually is.
--
-- "Traceable" means the opportunity's company has a person who replied on a
-- load this system made. "Touch only" means we invited someone there and an
-- opportunity later appeared, which is weaker and is reported as weaker
-- rather than folded into the headline number.
WITH touched AS (
    SELECT DISTINCT p.company_id, l.ledger_id, l.person_id
    FROM ledger l
    JOIN person p ON p.person_id = l.person_id
),
replied AS (
    SELECT DISTINCT t.company_id
    FROM touched t
    JOIN reply r
      ON r.person_id = t.person_id
     AND r.campaign_id IS NOT NULL
),
classified AS (
    SELECT
        o.opportunity_id,
        o.amount_usd,
        CASE
            WHEN rp.company_id IS NOT NULL THEN 'traceable through ledger'
            WHEN tc.company_id IS NOT NULL THEN 'campaign touch only'
            ELSE 'not growth touched'
        END AS evidence
    FROM opportunity o
    LEFT JOIN replied rp ON rp.company_id = o.company_id
    LEFT JOIN (SELECT DISTINCT company_id FROM touched) tc
           ON tc.company_id = o.company_id
    WHERE o.stage = 'alignment'
)
SELECT evidence, count(*) AS opportunities, sum(amount_usd) AS pipeline_usd
FROM classified
GROUP BY evidence
ORDER BY pipeline_usd DESC;
