-- Why the gate stack is a stack and not one combined filter.
--
-- The claim under test: each gate catches something the others structurally
-- cannot. A combined filter would be simpler, so the stack has to earn its
-- complexity. It earns it only if some gates are the sole reason a person was
-- stopped. `caught_alone` is that number, and it is the column that decides
-- whether a gate stays in the stack.
WITH hard_stops AS (
    SELECT DISTINCT person_id, audit_batch, gate_name
    FROM gate_block
    WHERE is_hard_stop
),
gates_per_person AS (
    SELECT person_id, audit_batch, count(*) AS gates_hit
    FROM hard_stops
    GROUP BY person_id, audit_batch
)
SELECT
    h.audit_batch,
    h.gate_name,
    count(*)                                        AS people_caught,
    count(*) FILTER (WHERE g.gates_hit = 1)         AS caught_alone,
    ROUND(CAST(100.0 * count(*) FILTER (WHERE g.gates_hit = 1)
               / count(*) AS NUMERIC), 1)           AS pct_unique_to_this_gate
FROM hard_stops h
JOIN gates_per_person g
  ON g.person_id = h.person_id
 AND g.audit_batch = h.audit_batch
GROUP BY h.audit_batch, h.gate_name
ORDER BY h.audit_batch, caught_alone DESC, people_caught DESC;
