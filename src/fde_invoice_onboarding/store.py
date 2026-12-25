"""The PostgreSQL tables. Every change is made inside one transaction, or not at all."""

import psycopg
from psycopg.rows import dict_row

SCHEMA = """
CREATE TABLE IF NOT EXISTS mappings (
    customer text NOT NULL,
    version int NOT NULL,
    columns jsonb NOT NULL,          -- [{header, fields, part}]
    words jsonb NOT NULL,            -- [{field, word, code}]
    note text NOT NULL,
    made_by text NOT NULL,
    made_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (customer, version)
);
CREATE TABLE IF NOT EXISTS files (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer text NOT NULL,
    name text NOT NULL,
    sha256 text NOT NULL,
    headers jsonb NOT NULL,
    rows jsonb NOT NULL,
    state text NOT NULL DEFAULT 'uploaded' CHECK (state IN ('uploaded', 'mapped')),
    revision int NOT NULL DEFAULT 1, -- goes up with every change, to notice outdated screens
    suggestion jsonb,
    warning text NOT NULL DEFAULT '',
    columns jsonb,
    words jsonb NOT NULL DEFAULT '[]',
    answers jsonb NOT NULL DEFAULT '[]',
    mapping_version int,
    ai text NOT NULL DEFAULT 'not used',
    ai_seconds real NOT NULL DEFAULT 0,
    ai_cost_usd real NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (customer, sha256)        -- the same file twice is one file
);
CREATE TABLE IF NOT EXISTS invoices (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    file_id bigint NOT NULL REFERENCES files,
    customer text NOT NULL,
    number text NOT NULL,
    state text NOT NULL DEFAULT 'needs review' CHECK (state IN
        ('needs review', 'approved', 'validated', 'delivered', 'failed')),
    ready_at_first boolean NOT NULL,
    issues jsonb NOT NULL,
    facts jsonb,
    xml text,
    approved_by text,
    attempts int NOT NULL DEFAULT 0,
    next_try timestamptz,
    receipt text,
    last_error text NOT NULL DEFAULT '',
    rejected boolean NOT NULL DEFAULT false,
    UNIQUE (file_id, number)
);
-- One number can be approved only once per customer, even from two different files.
CREATE UNIQUE INDEX IF NOT EXISTS one_approved_invoice ON invoices (customer, number)
    WHERE state <> 'needs review' AND NOT rejected;
CREATE TABLE IF NOT EXISTS events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    customer text NOT NULL,
    file_id bigint,
    invoice text NOT NULL DEFAULT '',
    actor text NOT NULL,             -- a person's name, "program", "AI" or "saved mapping"
    action text NOT NULL,
    field text NOT NULL DEFAULT '',
    line text NOT NULL DEFAULT '',
    old text NOT NULL DEFAULT '',
    new text NOT NULL DEFAULT '',
    rule text NOT NULL DEFAULT ''
);
CREATE OR REPLACE FUNCTION keep_events() RETURNS trigger LANGUAGE plpgsql AS
    $$ BEGIN RAISE EXCEPTION 'The audit trail cannot be changed'; END $$;
CREATE OR REPLACE TRIGGER events_are_final BEFORE UPDATE OR DELETE OR TRUNCATE ON events
    EXECUTE FUNCTION keep_events();
CREATE TABLE IF NOT EXISTS access_keys (
    fingerprint text PRIMARY KEY,    -- the key itself is never stored
    customer text NOT NULL,
    person text NOT NULL,
    made_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS uses (    -- counts for the use limits
    who text NOT NULL,
    what text NOT NULL,
    used int NOT NULL DEFAULT 1,
    since timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (who, what)
);
-- This table plays the outside network. It is a mock: nothing leaves this computer.
CREATE TABLE IF NOT EXISTS mock_network (
    key text PRIMARY KEY,
    xml_sha256 text NOT NULL,
    receipt text NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now()
);
"""


class Store:
    def __init__(self, url: str, schema: str = "public"):
        self.url, self.options = url, f"-c search_path={schema}"

    def connect(self) -> psycopg.Connection:
        """Use as `with store.connect() as db`. It saves at the end, or undoes on an error."""
        return psycopg.connect(
            self.url, row_factory=dict_row, connect_timeout=5, options=self.options
        )

    def create_tables(self) -> None:
        with self.connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(1)")  # one program at a time
            db.execute(SCHEMA)
