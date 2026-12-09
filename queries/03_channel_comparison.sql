-- The query that ended the email program.
--
-- Sends and replies are counted per channel from the touch table, not from a
-- vendor dashboard, because the dashboards disagreed with each other. Reply
-- rate is computed against sends for email and against invites for LinkedIn,
-- which is the comparison each channel's unit of work actually supports.
WITH sends AS (
    SELECT c.channel, count(*) AS touches
    FROM touch t
    JOIN ledger l   ON l.ledger_id = t.ledger_id
    JOIN campaign c ON c.campaign_id = l.campaign_id
    GROUP BY c.channel
),
outcomes AS (
    SELECT
        c.channel,
        count(DISTINCT l.ledger_id) FILTER (WHERE l.accepted_on IS NOT NULL) AS accepts,
        count(DISTINCT r.reply_id)                                           AS replies,
        count(DISTINCT r.reply_id) FILTER (WHERE r.sentiment = 'positive')   AS positive
    FROM ledger l
    JOIN campaign c ON c.campaign_id = l.campaign_id
    LEFT JOIN reply r
           ON r.person_id = l.person_id
          AND r.campaign_id = l.campaign_id
    GROUP BY c.channel
)
SELECT
    s.channel,
    s.touches,
    o.accepts,
    o.replies,
    o.positive,
    ROUND(CAST(100.0 * o.replies / NULLIF(s.touches, 0) AS NUMERIC), 3) AS reply_rate_pct
FROM sends s
JOIN outcomes o USING (channel)
ORDER BY reply_rate_pct DESC;
