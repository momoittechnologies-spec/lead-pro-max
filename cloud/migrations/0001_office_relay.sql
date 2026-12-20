-- Dedicated private pilot database. No lead/contact/evidence/body records.
CREATE TABLE IF NOT EXISTS relay_session (
 id INTEGER PRIMARY KEY CHECK(id=1),
 token_hash TEXT NOT NULL, key_hash TEXT NOT NULL, csrf TEXT NOT NULL,
 expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS relay_snapshot (
 id INTEGER PRIMARY KEY CHECK(id=1),
 received INTEGER NOT NULL, observed INTEGER NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS relay_request (
 id TEXT PRIMARY KEY,
 sector TEXT NOT NULL CHECK(sector IN ('HEALTHCARE','EDUCATION','HOSPITALITY')),
 limit_count INTEGER NOT NULL CHECK(limit_count BETWEEN 1 AND 20),
 created INTEGER NOT NULL, updated INTEGER NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('QUEUED','RUNNING','IMPORTED','REVIEW_REQUIRED','CANCELLED')),
 attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts>=0),
 ever_claimed INTEGER NOT NULL DEFAULT 0 CHECK(ever_claimed IN (0,1)),
 lease_hash TEXT, expires INTEGER,
 CHECK((state='RUNNING')=(lease_hash IS NOT NULL AND expires IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS relay_request_queue ON relay_request(state,created,id);
