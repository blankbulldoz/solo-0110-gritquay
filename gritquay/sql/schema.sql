CREATE TABLE IF NOT EXISTS part (
    bay text NOT NULL, roll text NOT NULL, slot integer NOT NULL,
    sha256 text NOT NULL, content bytea NOT NULL,
    PRIMARY KEY (bay, roll, slot)
);
CREATE TABLE IF NOT EXISTS seal (
    bay text NOT NULL, roll text NOT NULL, count integer NOT NULL,
    bytes integer NOT NULL, sha256 text NOT NULL,
    PRIMARY KEY (bay, roll)
);
CREATE TABLE IF NOT EXISTS event (
    bay text NOT NULL, ordinal bigint NOT NULL, request text NOT NULL,
    signature text NOT NULL, origin text NOT NULL, generation integer NOT NULL,
    payload jsonb NOT NULL, result jsonb NOT NULL, done boolean NOT NULL,
    sent_at timestamptz,
    PRIMARY KEY (bay, ordinal), UNIQUE (bay, request)
);
CREATE INDEX IF NOT EXISTS grit_pending ON event (bay, ordinal) WHERE NOT done;
