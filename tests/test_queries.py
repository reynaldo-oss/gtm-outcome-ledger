"""
Known-answer tests for every query in queries/.

The seed is fixed, so each query has exactly one right answer and the tests
assert it outright rather than checking a range. A query that silently starts
returning something else is the failure mode worth catching: wrong SQL does
not raise, it just answers a different question.
"""
from decimal import Decimal

from pathlib import Path

import pytest

QUERIES = sorted((Path(__file__).parent.parent / "queries").glob("*.sql"))


# --- every query runs and returns something -------------------------------

@pytest.mark.parametrize("path", QUERIES, ids=lambda p: p.stem)
def test_query_runs_and_returns_rows(q, path):
    assert q(path.read_text()), f"{path.name} returned no rows"


@pytest.mark.parametrize("path", QUERIES, ids=lambda p: p.stem)
def test_query_is_documented(path):
    """Each query opens with a comment saying what question it answers."""
    head = path.read_text().lstrip()
    assert head.startswith("--"), f"{path.name} has no leading comment"
    assert len(head.split("\n\n")[0]) > 60, f"{path.name} comment is too thin"


# --- 01 source coverage ----------------------------------------------------

def test_source_coverage(query_file):
    row = query_file("01")[0]
    assert row["ledger_rows"] == 12_151
    assert row["source_known"] == 11_884
    assert row["source_unknown"] == 267
    assert row["pct_known"] == Decimal("97.8")


# --- 02 reply attribution --------------------------------------------------

def test_reply_attribution(query_file):
    row = query_file("02")[0]
    assert row["replies"] == 190
    assert row["joined_to_a_load"] == 185
    assert row["orphaned"] == 5
    assert row["pct_traceable"] == Decimal("97.4")


# --- 03 channel comparison: the finding ------------------------------------

def test_email_reply_rate_is_the_finding(query_file):
    email = next(r for r in query_file("03") if r["channel"] == "email")
    assert email["touches"] == 7_263
    assert email["replies"] == 2
    assert email["reply_rate_pct"] == Decimal("0.028")


def test_linkedin_outperforms_email_by_two_orders_of_magnitude(query_file):
    rows = {r["channel"]: r for r in query_file("03")}
    ratio = rows["linkedin"]["reply_rate_pct"] / rows["email"]["reply_rate_pct"]
    assert ratio > 80
    assert rows["linkedin"]["accepts"] == 1_284


def test_channels_are_ranked_worst_last(query_file):
    rates = [r["reply_rate_pct"] for r in query_file("03")]
    assert rates == sorted(rates, reverse=True)


# --- 04 funnel -------------------------------------------------------------

def test_funnel_stages_are_monotonically_non_increasing(query_file):
    for row in query_file("04"):
        if row["channel"] != "linkedin":
            continue
        assert row["loaded"] >= row["approved"] >= row["invited"]
        assert row["invited"] >= row["accepted"] >= row["replied"]
        assert row["meetings"] >= row["held"]


def test_linkedin_invite_volume(query_file):
    li = next(r for r in query_file("04") if r["channel"] == "linkedin")
    assert li["invited"] == 8_009
    assert li["held"] == 9


# --- 05 enrichment ---------------------------------------------------------

def test_fit_screen_cut_off_target_reveals(query_file):
    rows = {r["regime"]: r for r in query_file("05")}
    assert rows["revealed without screen"]["off_target_pct"] == Decimal("60.3")
    assert rows["screened before reveal"]["off_target_pct"] == Decimal("6.8")


def test_credits_per_usable_lead_improved(query_file):
    rows = {r["regime"]: r for r in query_file("05")}
    before = rows["revealed without screen"]["credits_per_usable_lead"]
    after = rows["screened before reveal"]["credits_per_usable_lead"]
    assert after == Decimal("1.13")
    assert before == Decimal("2.52")
    assert after < before


# --- 06 gate marginal contribution -----------------------------------------

def test_every_audit_has_a_gate_that_caught_people_alone(query_file):
    rows = query_file("06")
    for batch in {r["audit_batch"] for r in rows}:
        alone = [r for r in rows if r["audit_batch"] == batch and r["caught_alone"] > 0]
        assert alone, f"{batch}: no gate earned its place in the stack"


def test_november_audit_hard_stop_total(query_file, q):
    n = q("""SELECT count(DISTINCT person_id) AS n FROM gate_block
             WHERE is_hard_stop AND audit_batch = 'nov_audit'""")[0]["n"]
    assert n == 204


def test_december_gate_fix_caught_52_the_stack_had_missed(query_file):
    dec = [r for r in query_file("06") if r["audit_batch"] == "dec_gate_fix"]
    assert len(dec) == 1, "the fix was one broadened gate, not a new stack"
    assert dec[0]["gate_name"] == "exclusion_list"
    assert dec[0]["caught_alone"] == 52
    assert dec[0]["pct_unique_to_this_gate"] == Decimal("100.0")


# --- 07 pipeline attribution -----------------------------------------------

def test_pipeline_is_split_by_strength_of_evidence(query_file):
    rows = {r["evidence"]: r for r in query_file("07")}
    assert rows["traceable through ledger"]["pipeline_usd"] == Decimal("229000.00")
    assert rows["campaign touch only"]["pipeline_usd"] == Decimal("125000.00")


def test_growth_touched_total_is_not_rounded_up(query_file):
    rows = {r["evidence"]: r for r in query_file("07")}
    total = (rows["traceable through ledger"]["pipeline_usd"]
             + rows["campaign touch only"]["pipeline_usd"])
    assert total == Decimal("354000.00")
    # The weaker half is a third of it. Reporting $354K without the split
    # would overstate what the ledger can actually evidence.
    assert rows["campaign touch only"]["pipeline_usd"] / total > Decimal("0.3")


# --- 08 CRM drift ----------------------------------------------------------

def test_most_repliers_are_absent_from_the_crm(query_file):
    row = query_file("08")[0]
    assert row["repliers"] == 190
    assert row["present_in_crm"] == 11
    assert row["pct_absent"] == Decimal("94.2")


# --- 09 rep conflicts ------------------------------------------------------

def test_split_firms(query_file):
    rows = {r["distinct_reps"]: r for r in query_file("09")}
    assert rows[2]["firms"] == 474
    assert 1 in rows and max(rows) == 2


# --- 10 cohorts ------------------------------------------------------------

def test_cohort_cumulative_matches_the_total(query_file):
    rows = query_file("10")
    assert rows[-1]["cumulative_loads"] == 12_151
    assert rows[-1]["cumulative_replies"] == 185   # the 5 orphans cannot cohort


def test_cohorts_are_ordered_and_first_week_has_no_delta(query_file):
    rows = query_file("10")
    assert rows[0]["wow_change"] is None
    weeks = [r["load_week"] for r in rows]
    assert weeks == sorted(weeks)
