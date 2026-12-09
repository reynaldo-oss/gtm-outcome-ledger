-- Loaded -> approved -> invited -> accepted -> replied -> meeting -> held,
-- by channel, with step-over-step conversion.
--
-- Each stage counts distinct ledger rows, so a person in two campaigns counts
-- twice. That is deliberate: the funnel measures work done, not people reached.
WITH stages AS (
    SELECT
        c.channel,
        count(*)                                                        AS loaded,
        count(*) FILTER (WHERE l.was_approved)                          AS approved,
        count(*) FILTER (WHERE l.invited_on  IS NOT NULL)               AS invited,
        count(*) FILTER (WHERE l.accepted_on IS NOT NULL)               AS accepted,
        count(DISTINCT r.reply_id)                                      AS replied,
        count(DISTINCT m.meeting_id)                                    AS meetings,
        count(DISTINCT m.meeting_id) FILTER (WHERE m.was_held)          AS held
    FROM ledger l
    JOIN campaign c ON c.campaign_id = l.campaign_id
    LEFT JOIN reply r
           ON r.person_id = l.person_id AND r.campaign_id = l.campaign_id
    LEFT JOIN meeting m ON m.person_id = l.person_id
    GROUP BY c.channel
)
SELECT
    channel, loaded, approved, invited, accepted, replied, meetings, held,
    ROUND(CAST(100.0 * accepted / NULLIF(invited, 0)  AS NUMERIC), 2) AS invite_to_accept_pct,
    ROUND(CAST(100.0 * replied  / NULLIF(accepted, 0) AS NUMERIC), 2) AS accept_to_reply_pct,
    ROUND(CAST(100.0 * held     / NULLIF(meetings, 0) AS NUMERIC), 2) AS meeting_show_rate_pct
FROM stages
ORDER BY loaded DESC;
