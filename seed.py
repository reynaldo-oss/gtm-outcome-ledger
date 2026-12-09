#!/usr/bin/env python3
"""
Generate a synthetic GTM outcome ledger.

The real ledger this models holds prospect data for an institutional client
and cannot be published. What is portable is the shape: the grain, the
cardinalities, the join paths and the specific pathologies worth querying.

So the volumes here are the real ones, and the headline rates are
constructed rather than sampled, which is what lets tests/ assert exact
answers. Everything else is random under a fixed seed.

    python3 seed.py          # writes CSVs into data/
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 7
DATA = Path(__file__).parent / "data"

# ---- target volumes, taken from the system being modelled -----------------
N_PERSON        = 32_115   # master registry
N_LEDGER        = 12_151   # one row per person per campaign
N_CAMPAIGN      = 68
N_REP           = 6
N_COMPANY       = 18_500
N_CRM_PERSON    = 16_952   # read-only CRM mirror
N_LI_LEDGER     = 10_100   # LinkedIn rows loaded
N_LI_APPROVED   = 9_676    # ... of which passed review
N_LI_INVITED    = 8_009    # ... of which were actually invited
N_EMAIL_APPROVED = 1_900
N_EMAIL_TOUCH   = 7_263
N_EMAIL_REPLY   = 2        # 0.03%. this is the finding, not a typo
N_LI_INVITE     = 8_009
N_LI_ACCEPT     = 1_284
N_REPLY         = 190
N_REPLY_JOINED  = 185      # the other 5 cannot be joined back to a load
N_LI_NOV_INVITE = 4_404
N_LI_NOV_ACCEPT = 723
N_LI_NOV_REPLY  = 155
N_BOTH_CHANNELS = 1_200    # people present in BOTH the email and LinkedIn systems
N_MEETING       = 15
N_MEETING_HELD  = 9
N_SPLIT_FIRMS   = 474      # firms split across rep seats before the lock
N_REPLIER_IN_CRM = 11      # 94.2% of repliers are absent from the CRM

# enrichment: before the fit screen, 60.3% of paid reveals were off-target.
N_ENRICH_UNSCREENED = 2_400
N_ENRICH_SCREENED   = 6_800
OFF_TARGET_UNSCREENED = 0.603
OFF_TARGET_SCREENED   = 0.068
# Not every reveal costs one credit: multi-source and retried reveals cost two.
# This is why credits-per-usable-lead (1.13) is worse than 1/on-target-rate.
N_DOUBLE_CHARGED    = 362

PROGRAM_START = date(2026, 8, 10)
NOV_START, NOV_END = date(2026, 11, 1), date(2026, 11, 30)

SOURCES = [  # (name, is_paid)
    ("apollo", True), ("sec_edgar", False), ("event", False),
    ("website_visitor", False), ("feed", False),
]
GATES = ["legacy_scrubber", "exclusion_list", "dnc", "already_replied",
         "title_rule", "one_firm_one_rep", "sequence_collision"]
SENIORITY = ["c_level", "vp", "director", "manager", "ic"]
INDUSTRIES = ["asset_management", "hedge_fund", "family_office", "exchange",
              "market_maker", "custody", "fintech", "venture"]
BANDS = ["1-10", "11-50", "51-200", "201-1000", "1000+"]

rng = random.Random(SEED)


def write(name, header, rows):
    DATA.mkdir(exist_ok=True)
    with open(DATA / f"{name}.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    print(f"  {name:<18} {len(rows):>7,} rows")


def d(start, end):
    return start + timedelta(days=rng.randint(0, (end - start).days))


def main():
    print(f"seeding (SEED={SEED})")

    # -- dimensions ---------------------------------------------------------
    companies = [
        (i, f"Company {i:05d}", f"company{i:05d}.example",
         rng.choice(INDUSTRIES), rng.choice(BANDS))
        for i in range(1, N_COMPANY + 1)
    ]
    write("company", ["company_id", "company_name", "domain", "industry",
                      "employee_band"], companies)

    sources = [(i, n, p) for i, (n, p) in enumerate(SOURCES, start=1)]
    write("source", ["source_id", "source_name", "is_paid"], sources)

    reps = [(i, f"Rep {i}", "linkedin" if i <= 4 else "email")
            for i in range(1, N_REP + 1)]
    write("rep", ["rep_id", "rep_name", "seat_channel"], reps)

    campaigns = []
    for cid in range(1, N_CAMPAIGN + 1):
        channel = "linkedin" if cid > 14 else "email"
        pool = [r[0] for r in reps if r[2] == channel]
        campaigns.append((cid, f"{channel}_campaign_{cid:03d}", channel,
                          rng.choice(pool), d(PROGRAM_START, date(2026, 11, 20))))
    write("campaign", ["campaign_id", "campaign_name", "channel", "rep_id",
                       "started_on"], campaigns)

    # -- people -------------------------------------------------------------
    # One firm normally maps to one rep. The first N_SPLIT_FIRMS companies are
    # deliberately split across seats: that is the conflict the lock resolved.
    firm_owner = {c[0]: rng.randint(1, N_REP) for c in companies}
    persons = []
    for pid in range(1, N_PERSON + 1):
        cid = rng.randint(1, N_COMPANY)
        persons.append([pid, cid, f"Title {rng.randint(1, 400)}",
                        rng.choice(SENIORITY), firm_owner[cid], "registered",
                        d(PROGRAM_START, date(2026, 12, 1))])

    # Split exactly N_SPLIT_FIRMS firms across two rep seats. Assigning owners
    # at random would leave the count to chance, and the count is asserted.
    by_company = {}
    for row in persons:
        by_company.setdefault(row[1], []).append(row)
    eligible = sorted(c for c, rows in by_company.items() if len(rows) >= 2)
    for cid in rng.sample(eligible, N_SPLIT_FIRMS):
        rows = by_company[cid]
        other = rng.choice([r for r in range(1, N_REP + 1) if r != rows[0][4]])
        rows[1][4] = other
    persons = [tuple(r) for r in persons]
    write("person", ["person_id", "company_id", "title", "seniority",
                     "owner_rep_id", "deployment_state", "added_on"], persons)

    # -- ledger: the fact table --------------------------------------------
    email_cids = [c[0] for c in campaigns if c[2] == "email"]
    li_cids = [c[0] for c in campaigns if c[2] == "linkedin"]
    n_email_ledger = N_LEDGER - N_LI_LEDGER

    # The grain is one row per person per campaign, so the person pool is
    # smaller than the ledger: N_BOTH_CHANNELS people appear in both an email
    # and a LinkedIn campaign. Any join keyed on person alone double-counts
    # them, which is the whole reason the grain is what it is.
    n_distinct = N_LEDGER - N_BOTH_CHANNELS
    pool = rng.sample(range(1, N_PERSON + 1), n_distinct)
    person_pool = (pool[:n_email_ledger]
                   + pool[n_email_ledger:]
                   + rng.sample(pool[:n_email_ledger], N_BOTH_CHANNELS))

    # 97.8% source-known. The remainder predates the registry and is NULL.
    known_ix = set(rng.sample(range(N_LEDGER), round(N_LEDGER * 0.978)))

    ledger, li_rows, em_rows = [], [], []
    for ix in range(N_LEDGER):
        is_email = ix < n_email_ledger
        row = [ix + 1, person_pool[ix],
               rng.choice(email_cids if is_email else li_cids),
               rng.randint(1, len(SOURCES)) if ix in known_ix else "",
               d(PROGRAM_START, date(2026, 11, 25)), False, "", ""]
        (em_rows if is_email else li_rows).append(row)
        ledger.append(row)

    # Each stage is drawn from the one before it. Loaded >= approved >=
    # invited >= accepted has to hold in the data, not just in the query:
    # you cannot invite someone who never passed review.
    for row in rng.sample(em_rows, N_EMAIL_APPROVED):
        row[5] = True
    approved_li = rng.sample(li_rows, N_LI_APPROVED)
    for row in approved_li:
        row[5] = True

    invited = rng.sample(approved_li, N_LI_INVITED)
    # Dates have to be derivable from each other, not drawn independently, or
    # rows end up invited before they were loaded. Email loads stop in October
    # because that is when the channel was killed; the November LinkedIn cohort
    # is the volume that replaced it.
    nov_ix = set(rng.sample(range(N_LI_INVITED), N_LI_NOV_INVITE))
    for row in em_rows:
        row[4] = d(PROGRAM_START, date(2026, 10, 15))
    for i, row in enumerate(invited):
        row[4] = (d(date(2026, 10, 25), date(2026, 11, 24)) if i in nov_ix
                  else d(PROGRAM_START, date(2026, 10, 25)))
        row[6] = row[4] + timedelta(days=rng.randint(1, 5))
    nov_rows = [invited[i] for i in sorted(nov_ix)]
    other_rows = [invited[i] for i in range(N_LI_INVITED) if i not in nov_ix]
    for row in (rng.sample(nov_rows, N_LI_NOV_ACCEPT)
                + rng.sample(other_rows, N_LI_ACCEPT - N_LI_NOV_ACCEPT)):
        row[7] = row[6] + timedelta(days=rng.randint(0, 5))

    write("ledger", ["ledger_id", "person_id", "campaign_id", "source_id",
                     "loaded_on", "was_approved", "invited_on", "accepted_on"],
          ledger)

    # -- touches: email runs a 3-4 step sequence, an invite is one action ---
    touches, tid = [], 0
    base, extra = divmod(N_EMAIL_TOUCH, n_email_ledger)
    counts = [base + 1] * extra + [base] * (n_email_ledger - extra)
    rng.shuffle(counts)
    for row, n in zip(em_rows, counts):
        for step in range(1, n + 1):
            tid += 1
            touches.append((tid, row[0], step, row[4] + timedelta(days=3 * step)))
    for row in invited:
        tid += 1
        touches.append((tid, row[0], 1, row[6]))
    write("touch", ["touch_id", "ledger_id", "touch_no", "sent_on"], touches)

    # -- replies ------------------------------------------------------------
    # 2 from email across 7,263 sends. 188 from LinkedIn, 155 of them in Nov.
    # Only invited rows can reply.
    picks = (rng.sample(em_rows, N_EMAIL_REPLY)
             + rng.sample(nov_rows, N_LI_NOV_REPLY)
             + rng.sample(other_rows, N_REPLY - N_EMAIL_REPLY - N_LI_NOV_REPLY))
    replies = []
    for rid, row in enumerate(picks, start=1):
        joined = rid <= N_REPLY_JOINED
        base_on = row[6] or row[4]
        replies.append((rid, row[1], row[2] if joined else "",
                        base_on + timedelta(days=rng.randint(1, 9)),
                        rng.choices(["positive", "not_now", "negative", "unsubscribe"],
                                    weights=[25, 20, 20, 35])[0]))
    write("reply", ["reply_id", "person_id", "campaign_id", "replied_on",
                    "sentiment"], replies)

    # -- meetings -----------------------------------------------------------
    positives = [r for r in replies if r[4] in ("positive", "not_now")]
    bookers = rng.sample(positives, N_MEETING)
    meetings = [(i, r[1], r[3] + timedelta(days=rng.randint(2, 14)),
                 i <= N_MEETING_HELD) for i, r in enumerate(bookers, start=1)]
    write("meeting", ["meeting_id", "person_id", "booked_on", "was_held"], meetings)

    # -- opportunities ------------------------------------------------------
    # 3 growth-touched opportunities worth $354K. Two of them are traceable
    # through the ledger because the replier is on a load; the third rests on
    # campaign-touch records only. That distinction is reported, not rounded up.
    company_of = {row[0]: row[1] for row in persons}
    touched_companies = {company_of[row[1]] for row in ledger}
    # A company counts as traceable only if someone there replied on a load we
    # can still point to. Companies whose only reply is orphaned do not qualify.
    replied_companies = {company_of[r[1]] for r in replies if r[2] != ""}

    traceable = rng.sample(sorted(replied_companies), 2)
    touch_only = rng.choice(sorted(touched_companies - replied_companies))
    growth = [(1, traceable[0], 129_000.00),
              (2, traceable[1], 100_000.00),
              (3, touch_only,   125_000.00)]
    opps = [(oid, cid, amt, "alignment", date(2026, 11, 20)) for oid, cid, amt in growth]

    # The rest of the CRM. Drawn from companies outbound never touched, because
    # an opportunity at a touched company is exactly what the query is trying
    # to isolate, and seeding those at random would drown the signal.
    untouched = sorted(set(range(1, N_COMPANY + 1)) - touched_companies)
    for oid, cid in enumerate(rng.sample(untouched, 400), start=4):
        opps.append((oid, cid, float(rng.randrange(20, 400) * 1000),
                     rng.choice(["discovery", "alignment", "closed_won", "closed_lost"]),
                     d(date(2025, 1, 1), date(2026, 12, 1))))

    write("opportunity", ["opportunity_id", "company_id", "amount_usd", "stage",
                          "created_on"], opps)

    # -- CRM mirror ---------------------------------------------------------
    # Only 11 of 190 repliers exist in the CRM. The outbound system and the
    # system of record drifted apart; a model that assumed they agreed could
    # not show that.
    replier_ids = {r[1] for r in replies}
    in_crm = set(rng.sample(sorted(replier_ids), N_REPLIER_IN_CRM))
    others = [p for p in range(1, N_PERSON + 1) if p not in replier_ids]
    crm_ids = sorted(in_crm) + rng.sample(others, N_CRM_PERSON - N_REPLIER_IN_CRM)
    write("crm_person", ["crm_person_id", "person_id", "created_on"],
          [(i, pid, d(date(2024, 1, 1), date(2026, 12, 1)))
           for i, pid in enumerate(crm_ids, start=1)])

    # -- enrichment ---------------------------------------------------------
    enrich, eid = [], 0
    for n, screened, off in ((N_ENRICH_UNSCREENED, False, OFF_TARGET_UNSCREENED),
                             (N_ENRICH_SCREENED, True, OFF_TARGET_SCREENED)):
        n_off = round(n * off)
        flags = [False] * n_off + [True] * (n - n_off)
        rng.shuffle(flags)
        lo, hi = (date(2026, 8, 10), date(2026, 9, 30)) if not screened \
            else (date(2026, 10, 1), date(2026, 12, 1))
        extra = set(rng.sample(range(n), N_DOUBLE_CHARGED)) if screened else set()
        for i, on_target in enumerate(flags):
            eid += 1
            score = round(rng.uniform(0.55, 0.99), 3) if screened else ""
            enrich.append((eid, rng.randint(1, N_PERSON), d(lo, hi), screened,
                           score, True, 2.0 if i in extra else 1.0, on_target))
    write("enrichment_event", ["enrichment_id", "person_id", "requested_on",
                               "screened_first", "fit_score", "was_revealed",
                               "credits_spent", "was_on_target"], enrich)

    # -- gate blocks --------------------------------------------------------
    # One row per gate per person per audit. A person stopped by three gates
    # gets three rows, which is what makes marginal contribution measurable.
    blocks, bid = [], 0
    for batch, n_hard, when, sole in (
        ("nov_audit", 204, date(2026, 11, 14), {"exclusion_list": 61, "dnc": 44,
                                                "already_replied": 33}),
        ("dec_gate_fix", 52, date(2026, 12, 3), {"exclusion_list": 52}),
    ):
        people = rng.sample(range(1, N_PERSON + 1), n_hard)
        i = 0
        for gate, count in sole.items():       # caught by this gate alone
            for pid in people[i:i + count]:
                bid += 1
                blocks.append((bid, pid, gate, batch, when, True))
            i += count
        for pid in people[i:]:                 # caught by two or more
            for gate in rng.sample(GATES, rng.randint(2, 3)):
                bid += 1
                blocks.append((bid, pid, gate, batch, when, True))
        for pid in rng.sample(range(1, N_PERSON + 1), n_hard * 4):   # soft blocks
            bid += 1
            blocks.append((bid, pid, rng.choice(GATES), batch, when, False))
    write("gate_block", ["gate_block_id", "person_id", "gate_name", "audit_batch",
                         "blocked_on", "is_hard_stop"], blocks)

    print("done")


if __name__ == "__main__":
    main()
