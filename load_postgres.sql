-- Load the same CSVs into PostgreSQL.
--
--     createdb ledger
--     psql ledger -f schema.sql -f load_postgres.sql
--
-- Unverified: see the note in README. If you run it and it works, or does
-- not, that is worth a line in an issue.
\copy company          FROM 'data/company.csv'          CSV HEADER NULL ''
\copy source           FROM 'data/source.csv'           CSV HEADER NULL ''
\copy rep              FROM 'data/rep.csv'              CSV HEADER NULL ''
\copy campaign         FROM 'data/campaign.csv'         CSV HEADER NULL ''
\copy person           FROM 'data/person.csv'           CSV HEADER NULL ''
\copy crm_person       FROM 'data/crm_person.csv'       CSV HEADER NULL ''
\copy ledger           FROM 'data/ledger.csv'           CSV HEADER NULL ''
\copy touch            FROM 'data/touch.csv'            CSV HEADER NULL ''
\copy reply            FROM 'data/reply.csv'            CSV HEADER NULL ''
\copy meeting          FROM 'data/meeting.csv'          CSV HEADER NULL ''
\copy opportunity      FROM 'data/opportunity.csv'      CSV HEADER NULL ''
\copy enrichment_event FROM 'data/enrichment_event.csv' CSV HEADER NULL ''
\copy gate_block       FROM 'data/gate_block.csv'       CSV HEADER NULL ''
