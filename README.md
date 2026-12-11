# GTM outcome ledger

A dimensional model and query suite for outbound revenue attribution: what was
loaded, what it cost, which gates stopped it, what replied, and which pipeline
can actually be evidenced back to a load.

It is a portable version of a system I built as the founding GTM engineer at an
institutional crypto prime broker, where the ledger replaced a CRM that the
Head of Marketing had told me directly he did not trust. Of 94 meetings on
record there, 41 had no corresponding CRM entry.

```bash
pip install -r requirements-dev.txt
make query     # seed, build, and run all ten queries
make test      # 99 tests: 65 known-answer/invariant + 34 postgres compat, offline, ~1s
```

## The data is synthetic, and that is the point

The real ledger holds prospect and client data for a regulated financial
institution. None of it is publishable, and an anonymized extract would still
be their data with the names filed off.

What is portable is the shape. So `seed.py` generates the real cardinalities
(32,115 people, 12,151 ledger rows, 68 campaigns, 6 seats) with the real
headline rates constructed rather than sampled, under a fixed seed. That makes
every number below reproducible on your machine, and it is what lets the tests
assert exact answers instead of ranges.

## The one decision that matters

**The ledger grain is one row per person per campaign.**

A person legitimately appears in several campaigns over time. In this data
1,200 people exist in both the email and the LinkedIn systems, which is drawn
from a real finding: nearly 2,000 did. Collapse to one row per person and
attribution becomes unanswerable the moment anyone is touched twice, which is
exactly when attribution starts to matter.

`tests/test_model.py` makes that concrete rather than asserting it in prose:
`test_joining_on_person_alone_overcounts` runs both joins and shows the sloppy
one returning more rows than exist.

Two smaller decisions follow from the same instinct:

- **Unknown source is `NULL`, never a category called `other`.** A bucket
  passes a coverage check. A NULL does not.
- **A reply that cannot be joined back to a load keeps a `NULL` campaign.**
  That is not a dirty row to be cleaned. It is the measured size of the
  attribution gap, and `02_reply_attribution.sql` reports it: 185 of 190.

## The queries

| | Question | What it shows here |
|---|---|---|
| `01` | Can the ledger name where each person came from? | 97.8% source-known, 267 honest NULLs |
| `02` | Does every reply join back to a load? | 185 of 190; 5 orphaned |
| `03` | Which channel actually works? | email 0.028%, LinkedIn 2.285% |
| `04` | Where does the funnel leak, per channel? | 10,100 → 9,676 → 8,009 → 1,284 |
| `05` | What was the free fit screen worth in credits? | off-target reveals 60.3% → 6.8% |
| `06` | Does each gate earn its place in the stack? | marginal contribution per gate |
| `07` | How much pipeline can we actually evidence? | $229K traceable, $125K touch-only |
| `08` | Have outbound and the CRM drifted apart? | 94.2% of repliers absent from CRM |
| `09` | Is one-firm-one-rep being violated? | 474 firms split across seats |
| `10` | Which load cohorts converted? | weekly rate, running total, WoW delta |

Three are worth opening on their own.

**`03` is the query that ended an email program.** I had built that sending
infrastructure, scaled it from 4 inboxes to 12, and taken daily capacity from
roughly 150 to 600. Then I measured it: 7,263 sends, 2 replies. I recommended
abandoning my own work and moving the spend to LinkedIn.

**`06` tests an architectural claim rather than reporting a number.** The gate
stack is seven gates, not one combined filter, and that complexity has to earn
itself. It only does if some gates are the *sole* reason a person was stopped.
`caught_alone` is that column. It is also why `gate_block` holds one row per
gate per person per audit: collapsing to one row per person would make the
question unaskable.

**`07` refuses to round up.** It splits pipeline by how strong the evidence
is. $229K is traceable through the ledger to a reply; $125K rests on campaign
touch records only. The headline number is $354K, and reporting it without the
split would overstate what the system can actually prove.

## Testing

```
tests/test_queries.py   known answers for all ten queries
tests/test_model.py     invariants of the model itself
```

Wrong SQL does not raise. It answers a different question and keeps a straight
face, so the suite asserts exact values against the fixed seed.

The invariant tests are the ones that earned their keep. `test_stage_counts_
narrow_monotonically` caught a real defect in the first draft: the generator
was producing 8,009 invitations against 6,392 approved rows, because approval
was being spread across both channels while invitations were LinkedIn-only. No
query raised an error. The funnel simply reported a stage that grew, and four
of the ten queries were quietly wrong. A second run caught rows invited before
they were loaded, from drawing dates independently instead of deriving them.

## Portability

The DDL and all ten queries are written to the common subset of DuckDB and
PostgreSQL 14+: no vendor types, no `SERIAL`, every subquery in `FROM`
aliased, every `ROUND` cast to `NUMERIC` first.

**Executed on DuckDB. Grammar-verified against PostgreSQL.**
`tests/test_postgres_compat.py` parses `schema.sql` and all ten queries with
libpg_query (via `pglast`), which is the parser PostgreSQL itself uses, and
asserts the two divergences a parser cannot see:

- `round(double precision, integer)` has no PostgreSQL overload, so every
  `ROUND` with a precision argument must `CAST(... AS NUMERIC)` first.
- `integer / integer` truncates in PostgreSQL and does not in DuckDB. An
  enclosing `CAST` does not save it, because the division happens first. The
  check is depth-aware and schema-aware for that reason.

Those checks are mutation-tested: injecting each violation makes them fail.

**What is still untested:** nothing here has run against a live server, so
`load_postgres.sql` remains unexercised. Syntax and the known type traps are
covered; execution, `\copy` behaviour and performance are not.

## Files

```
schema.sql           13 tables, documented inline
seed.py              deterministic generator (SEED=7)
build.py             loads CSVs into DuckDB; --query N to run one
queries/             the ten queries
tests/               99 tests (65 model + 34 postgres compatibility)
load_postgres.sql    \copy loader, not yet run against a server
```
