-- How far the outbound system and the system of record have drifted.
--
-- An anti-join, not a count of what matched. The interesting population is
-- the people who replied to us and do not exist in the CRM at all, because
-- those are the ones no rep will ever follow up.
WITH repliers AS (
    SELECT DISTINCT person_id FROM reply
)
SELECT
    count(*)                                                AS repliers,
    count(c.person_id)                                      AS present_in_crm,
    count(*) - count(c.person_id)                           AS absent_from_crm,
    ROUND(CAST(100.0 * (count(*) - count(c.person_id))
               / count(*) AS NUMERIC), 1)                   AS pct_absent
FROM repliers r
LEFT JOIN crm_person c ON c.person_id = r.person_id;
