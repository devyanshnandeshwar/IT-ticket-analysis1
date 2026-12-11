-- Immutable corpus versions retain previous snapshots for atomic activation/rollback.
-- Legacy rows remain stored but are invisible until a complete corpus is activated.
CREATE TABLE evidence_corpora (
    version text PRIMARY KEY,
    source_count integer NOT NULL CHECK (source_count > 0),
    embedding_model text NOT NULL CHECK (embedding_model = 'text-embedding-3-small'),
    embedding_dimensions integer NOT NULL CHECK (embedding_dimensions = 1536),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE active_evidence_corpus (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    version text NOT NULL REFERENCES evidence_corpora(version)
);
ALTER TABLE evidence_sources ADD COLUMN corpus_version text NOT NULL DEFAULT 'legacy';
ALTER TABLE evidence_sources DROP CONSTRAINT evidence_sources_pkey;
ALTER TABLE evidence_sources ADD PRIMARY KEY (corpus_version,id);
ALTER TABLE evidence_corpora ENABLE ROW LEVEL SECURITY;
ALTER TABLE active_evidence_corpus ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON evidence_corpora,active_evidence_corpus FROM PUBLIC;
GRANT SELECT ON evidence_corpora,active_evidence_corpus TO ticket_api;
CREATE POLICY api_corpora ON evidence_corpora FOR SELECT TO ticket_api USING (true);
CREATE POLICY api_active_corpus ON active_evidence_corpus FOR SELECT TO ticket_api USING (true);
CREATE INDEX evidence_active_corpus ON evidence_sources(corpus_version);
