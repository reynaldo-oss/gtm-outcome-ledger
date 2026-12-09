-- One firm, one rep. Where is that violated?
--
-- Two allocators meant reps drifted into each other's accounts, and nobody
-- could see it because each system looked internally consistent. This is the
-- query that sizes the problem before the lock resolves it.
WITH firm_reps AS (
    SELECT
        p.company_id,
        count(DISTINCT p.owner_rep_id) AS distinct_reps,
        count(*)                       AS people
    FROM person p
    WHERE p.owner_rep_id IS NOT NULL
    GROUP BY p.company_id
)
SELECT
    distinct_reps,
    count(*)        AS firms,
    sum(people)     AS people_affected
FROM firm_reps
GROUP BY distinct_reps
ORDER BY distinct_reps;
