-- GTM outcome ledger: schema.
--
-- Portable DDL, written to the common subset of DuckDB and PostgreSQL 14+:
-- no vendor types, no SERIAL, every subquery aliased. Verified on DuckDB.
-- Postgres is believed-compatible but is NOT exercised by the test suite,
-- because no Postgres was available where this was built. See README.
--
-- The grain of `ledger` is one row per person per campaign. That is the
-- single most important decision in this model. Collapsing to one row per
-- person makes attribution unanswerable the moment anyone is touched twice,
-- which is exactly when attribution starts to matter.

DROP TABLE IF EXISTS gate_block;
DROP TABLE IF EXISTS enrichment_event;
DROP TABLE IF EXISTS opportunity;
DROP TABLE IF EXISTS meeting;
DROP TABLE IF EXISTS reply;
DROP TABLE IF EXISTS touch;
DROP TABLE IF EXISTS ledger;
DROP TABLE IF EXISTS crm_person;
DROP TABLE IF EXISTS person;
DROP TABLE IF EXISTS campaign;
DROP TABLE IF EXISTS rep;
DROP TABLE IF EXISTS source;
DROP TABLE IF EXISTS company;

-- ---------------------------------------------------------------- dimensions

CREATE TABLE company (
    company_id      INTEGER PRIMARY KEY,
    company_name    VARCHAR NOT NULL,
    domain          VARCHAR NOT NULL,
    industry        VARCHAR NOT NULL,
    employee_band   VARCHAR NOT NULL
);

CREATE TABLE source (
    source_id       INTEGER PRIMARY KEY,
    source_name     VARCHAR NOT NULL,   -- apollo, sec_edgar, event, website_visitor, feed
    is_paid         BOOLEAN NOT NULL    -- does acquiring a contact here cost credits
);

CREATE TABLE rep (
    rep_id          INTEGER PRIMARY KEY,
    rep_name        VARCHAR NOT NULL,
    seat_channel    VARCHAR NOT NULL    -- email | linkedin
);

CREATE TABLE campaign (
    campaign_id     INTEGER PRIMARY KEY,
    campaign_name   VARCHAR NOT NULL,
    channel         VARCHAR NOT NULL,   -- email | linkedin
    rep_id          INTEGER NOT NULL REFERENCES rep(rep_id),
    started_on      DATE NOT NULL
);

-- The master registry. One row per real person, regardless of how many
-- campaigns they appear in. `owner_rep_id` is what enforces one-firm-one-rep.
CREATE TABLE person (
    person_id        INTEGER PRIMARY KEY,
    company_id       INTEGER NOT NULL REFERENCES company(company_id),
    title            VARCHAR NOT NULL,
    seniority        VARCHAR NOT NULL,  -- c_level | vp | director | manager | ic
    owner_rep_id     INTEGER REFERENCES rep(rep_id),
    deployment_state VARCHAR NOT NULL,  -- registered | approved | deployed | blocked
    added_on         DATE NOT NULL
);

-- Read-only mirror of the CRM, so analysis never rate-limits production.
-- Deliberately a separate table from `person`: the whole point is that the
-- two drift apart, and a model that assumes they agree cannot measure it.
CREATE TABLE crm_person (
    crm_person_id   INTEGER PRIMARY KEY,
    person_id       INTEGER REFERENCES person(person_id),
    created_on      DATE NOT NULL
);

-- ------------------------------------------------------------------- facts

CREATE TABLE ledger (
    ledger_id       INTEGER PRIMARY KEY,
    person_id       INTEGER NOT NULL REFERENCES person(person_id),
    campaign_id     INTEGER NOT NULL REFERENCES campaign(campaign_id),
    source_id       INTEGER REFERENCES source(source_id),  -- NULL = source unknown
    loaded_on       DATE NOT NULL,
    was_approved    BOOLEAN NOT NULL,
    invited_on      DATE,
    accepted_on     DATE
);

CREATE TABLE touch (
    touch_id        INTEGER PRIMARY KEY,
    ledger_id       INTEGER NOT NULL REFERENCES ledger(ledger_id),
    touch_no        INTEGER NOT NULL,
    sent_on         DATE NOT NULL
);

-- campaign_id is nullable on purpose. A reply that cannot be joined back to
-- a load is the honest representation of an attribution gap, and counting
-- those is one of the queries.
CREATE TABLE reply (
    reply_id        INTEGER PRIMARY KEY,
    person_id       INTEGER NOT NULL REFERENCES person(person_id),
    campaign_id     INTEGER REFERENCES campaign(campaign_id),
    replied_on      DATE NOT NULL,
    sentiment       VARCHAR NOT NULL   -- positive | not_now | negative | unsubscribe
);

CREATE TABLE meeting (
    meeting_id      INTEGER PRIMARY KEY,
    person_id       INTEGER NOT NULL REFERENCES person(person_id),
    booked_on       DATE NOT NULL,
    was_held        BOOLEAN NOT NULL
);

CREATE TABLE opportunity (
    opportunity_id  INTEGER PRIMARY KEY,
    company_id      INTEGER NOT NULL REFERENCES company(company_id),
    amount_usd      NUMERIC(14,2) NOT NULL,
    stage           VARCHAR NOT NULL,
    created_on      DATE NOT NULL
);

-- One row per enrichment decision. `fit_score` is computed free; `was_revealed`
-- is the paid action. Screening before spending is the whole point.
CREATE TABLE enrichment_event (
    enrichment_id   INTEGER PRIMARY KEY,
    person_id       INTEGER NOT NULL REFERENCES person(person_id),
    requested_on    DATE NOT NULL,
    screened_first  BOOLEAN NOT NULL,  -- was the free fit screen run before paying
    fit_score       DOUBLE PRECISION,
    was_revealed    BOOLEAN NOT NULL,
    credits_spent   DOUBLE PRECISION NOT NULL,
    was_on_target   BOOLEAN NOT NULL
);

-- One row per gate per person per audit. A person blocked by three gates has
-- three rows. That redundancy is required to measure marginal contribution:
-- which gates caught something no other gate would have.
CREATE TABLE gate_block (
    gate_block_id   INTEGER PRIMARY KEY,
    person_id       INTEGER NOT NULL REFERENCES person(person_id),
    gate_name       VARCHAR NOT NULL,
    audit_batch     VARCHAR NOT NULL,
    blocked_on      DATE NOT NULL,
    is_hard_stop    BOOLEAN NOT NULL
);
