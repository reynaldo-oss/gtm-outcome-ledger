"""
Invariants of the model itself, independent of any particular query.

These are the tests that earn their keep. A wrong number in a report is
visible; a broken invariant is not, and every query downstream inherits it.
The stage-subset test below caught a real defect in the first draft of the
generator: more rows were invited than had ever been approved.
"""
import pytest

CHILD_PARENT = [
    ("ledger", "person_id", "person", "person_id"),
    ("ledger", "campaign_id", "campaign", "campaign_id"),
    ("ledger", "source_id", "source", "source_id"),
    ("touch", "ledger_id", "ledger", "ledger_id"),
    ("reply", "person_id", "person", "person_id"),
    ("reply", "campaign_id", "campaign", "campaign_id"),
    ("meeting", "person_id", "person", "person_id"),
    ("opportunity", "company_id", "company", "company_id"),
    ("person", "company_id", "company", "company_id"),
    ("person", "owner_rep_id", "rep", "rep_id"),
    ("campaign", "rep_id", "rep", "rep_id"),
    ("crm_person", "person_id", "person", "person_id"),
    ("enrichment_event", "person_id", "person", "person_id"),
    ("gate_block", "person_id", "person", "person_id"),
]


@pytest.mark.parametrize("child,fk,parent,pk", CHILD_PARENT,
                         ids=[f"{c}.{f}" for c, f, _, _ in CHILD_PARENT])
def test_no_orphan_foreign_keys(q, child, fk, parent, pk):
    n = q(f"""SELECT count(*) AS n FROM {child} c
              LEFT JOIN {parent} p ON p.{pk} = c.{fk}
              WHERE c.{fk} IS NOT NULL AND p.{pk} IS NULL""")[0]["n"]
    assert n == 0


def test_ledger_grain_is_one_row_per_person_per_campaign(q):
    dupes = q("""SELECT count(*) AS n FROM (
                   SELECT person_id, campaign_id FROM ledger
                   GROUP BY person_id, campaign_id HAVING count(*) > 1) dupes""")[0]["n"]
    assert dupes == 0


def test_some_people_appear_in_more_than_one_campaign(q):
    """If they did not, the grain would be decorative and a join on person
    alone would give the same answer. It does not."""
    n = q("""SELECT count(*) AS n FROM (
               SELECT person_id FROM ledger
               GROUP BY person_id HAVING count(*) > 1) repeat_people""")[0]["n"]
    assert n == 1_200


def test_joining_on_person_alone_overcounts(q):
    """The concrete cost of ignoring the grain."""
    correct = q("""SELECT count(*) AS n FROM reply r JOIN ledger l
                   ON l.person_id = r.person_id AND l.campaign_id = r.campaign_id""")[0]["n"]
    sloppy = q("""SELECT count(*) AS n FROM reply r JOIN ledger l
                  ON l.person_id = r.person_id""")[0]["n"]
    assert sloppy > correct


# --- stage subsets: the invariant that caught the first bug ----------------

def test_invited_rows_were_all_approved(q):
    n = q("""SELECT count(*) AS n FROM ledger
             WHERE invited_on IS NOT NULL AND NOT was_approved""")[0]["n"]
    assert n == 0


def test_accepted_rows_were_all_invited(q):
    n = q("""SELECT count(*) AS n FROM ledger
             WHERE accepted_on IS NOT NULL AND invited_on IS NULL""")[0]["n"]
    assert n == 0


def test_stage_counts_narrow_monotonically(q):
    row = q("""SELECT count(*) AS loaded,
                      count(*) FILTER (WHERE was_approved) AS approved,
                      count(invited_on) AS invited,
                      count(accepted_on) AS accepted
               FROM ledger l JOIN campaign c USING (campaign_id)
               WHERE c.channel = 'linkedin'""")[0]
    assert row["loaded"] >= row["approved"] >= row["invited"] >= row["accepted"]
    assert (row["loaded"], row["approved"], row["invited"], row["accepted"]) \
        == (10_100, 9_676, 8_009, 1_284)


# --- time ------------------------------------------------------------------

def test_nothing_is_invited_before_it_was_loaded(q):
    n = q("SELECT count(*) AS n FROM ledger WHERE invited_on < loaded_on")[0]["n"]
    assert n == 0


def test_nothing_is_accepted_before_it_was_invited(q):
    n = q("SELECT count(*) AS n FROM ledger WHERE accepted_on < invited_on")[0]["n"]
    assert n == 0


def test_touches_never_precede_their_load(q):
    n = q("""SELECT count(*) AS n FROM touch t JOIN ledger l USING (ledger_id)
             WHERE t.sent_on < l.loaded_on""")[0]["n"]
    assert n == 0


def test_replies_follow_a_touch(q):
    n = q("""SELECT count(*) AS n FROM reply r
             JOIN ledger l ON l.person_id = r.person_id
                          AND l.campaign_id = r.campaign_id
             WHERE r.replied_on < l.loaded_on""")[0]["n"]
    assert n == 0


# --- channel semantics -----------------------------------------------------

def test_email_has_no_accepts(q):
    """`accepted_on` is a LinkedIn concept. Email rows carrying one would mean
    the channel column and the fact columns disagree."""
    n = q("""SELECT count(*) AS n FROM ledger l JOIN campaign c USING (campaign_id)
             WHERE c.channel = 'email' AND l.accepted_on IS NOT NULL""")[0]["n"]
    assert n == 0


def test_campaign_channel_matches_its_rep_seat(q):
    n = q("""SELECT count(*) AS n FROM campaign c JOIN rep r USING (rep_id)
             WHERE c.channel <> r.seat_channel""")[0]["n"]
    assert n == 0


def test_source_unknown_is_null_not_a_category(q):
    """A bucket called 'unknown' would silently pass a coverage check."""
    names = {r["source_name"] for r in q("SELECT source_name FROM source")}
    assert not {"unknown", "other", "n/a", ""} & names
    assert q("SELECT count(*) AS n FROM ledger WHERE source_id IS NULL")[0]["n"] == 267
