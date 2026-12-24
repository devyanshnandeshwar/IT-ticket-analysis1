"""Memory and PostgreSQL persistence adapters for the ticket workflow."""

import copy
import hashlib
import json
import threading
from contextlib import contextmanager
from pathlib import Path

from .retrieval import (
    EMBEDDING_DIMENSIONS as EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL as EMBEDDING_MODEL,
    HISTORICAL_OBSERVATION,
    HISTORICAL_OBSERVATION_WEIGHT,
    STOPWORDS as STOPWORDS,
    UNSUCCESSFUL_HISTORY_WEIGHT,
    corpus_fingerprint as corpus_fingerprint,
    eligible as eligible,
    ranked as ranked,
    retrieval_policy as retrieval_policy,
    retrieval_settings as retrieval_settings,
    search_sources,
    tokens as tokens,
    validate_embedding as validate_embedding,
)

TABLES = {'sessions', 'tickets', 'analyses', 'feedback', 'outcomes'}


def demo_sources():
    root = Path(__file__).parents[1] / 'data'
    supplied = root / 'supplied' / 'sources.json'
    return json.loads((supplied if supplied.exists() else root / 'sources.json').read_text())


class Conflict(Exception):
    pass


class MemoryStore:
    """Explicit disposable demo/test repository. Never selected implicitly in hosted mode."""

    kind = 'memory-demo'

    def __init__(self, sources=None):
        self.rows = {table: {} for table in TABLES}
        self.custom_sources = sources is not None
        self.sources = copy.deepcopy(demo_sources() if sources is None else sources)
        self.corpus_version = corpus_fingerprint(self.sources)
        self.responses = {}
        self.classification_budgets = {}
        self.lock = threading.RLock()

    def save(self, table, row):
        with self.lock:
            self.rows[table][row['id']] = copy.deepcopy(row)
        return row

    def ready(self):
        return bool(self.sources)

    def training_sources(self, now):
        return [
            copy.deepcopy(s)
            for s in self.sources
            if s['source_type'] == 'ticket'
            and s.get('status', '').lower() == 'resolved'
            and eligible(s, {}, now)
        ]

    def budget_usage(self, day):
        with self.lock:
            return self.classification_budgets.get(day, 0)

    def reserve_classification_tokens(self, day, amount, limit):
        with self.lock:
            used = self.classification_budgets.get(day, 0)
            if amount <= 0 or used + amount > limit:
                return False
            self.classification_budgets[day] = used + amount
            return True

    def release_classification_tokens(self, day, amount):
        with self.lock:
            used = self.classification_budgets.get(day, 0)
            if 0 < amount <= used:
                self.classification_budgets[day] = used - amount

    def get(self, table, row_id):
        with self.lock:
            return copy.deepcopy(self.rows[table].get(row_id))

    def list(self, table, session_id):
        with self.lock:
            return copy.deepcopy(
                [r for r in self.rows[table].values() if r.get('session_id') == session_id]
            )

    def atomic(self, scope, key, payload, action):
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        with self.lock:
            previous = self.responses.get((scope, key))
            if previous:
                if previous[0] != fingerprint:
                    raise Conflict('Idempotency key was already used with different input')
                return copy.deepcopy(previous[1])
            snapshot = copy.deepcopy(self.rows)
            try:
                result = action()
            except Exception:
                self.rows = snapshot
                raise
            self.responses[(scope, key)] = (fingerprint, copy.deepcopy(result))
            return result

    def search(self, query, filters, now, embedding=None):
        return search_sources(self.sources, query, filters, now, self.corpus_version, embedding)


class PostgresStore:
    kind = 'postgres'

    def __init__(self, url):
        from psycopg_pool import ConnectionPool

        self.url = url
        self.pool = ConnectionPool(
            url, min_size=1, max_size=5, timeout=10, open=True, kwargs={'autocommit': True}
        )
        self.local = threading.local()

    @contextmanager
    def connection(self):
        current = getattr(self.local, 'connection', None)
        if current is not None:
            yield current
        else:
            with self.pool.connection() as connection:
                yield connection

    def save(self, table, row):
        from psycopg import sql
        from psycopg.types.json import Jsonb

        assert table in TABLES
        with self.connection() as conn:
            conn.execute(
                sql.SQL(
                    'INSERT INTO {} (id, session_id, payload) VALUES (%s,%s,%s) '
                    'ON CONFLICT (id) DO UPDATE SET payload=EXCLUDED.payload'
                ).format(sql.Identifier(table)),
                (row['id'], row.get('session_id', row['id']), Jsonb(row)),
            )
        return row

    @property
    def corpus_version(self):
        with self.connection() as conn:
            row = conn.execute(
                'SELECT version FROM active_evidence_corpus WHERE singleton'
            ).fetchone()
        return row[0] if row else None

    def ready(self):
        with self.connection() as conn:
            return bool(
                conn.execute(
                    'SELECT EXISTS(SELECT 1 FROM evidence_sources WHERE corpus_version=(SELECT version FROM active_evidence_corpus WHERE singleton))'
                ).fetchone()[0]
            )

    def training_sources(self, now):
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT payload FROM evidence_sources WHERE payload->>'visibility'='demo' "
                'AND corpus_version=(SELECT version FROM active_evidence_corpus WHERE singleton) '
                "AND payload->>'source_type'='ticket' AND lower(payload->>'status')='resolved' "
                "AND (payload->>'available_at')::timestamptz <= %s ORDER BY id",
                (now,),
            ).fetchall()
        return [row[0] for row in rows]

    def budget_usage(self, day):
        with self.connection() as conn:
            row = conn.execute('SELECT reserved_tokens FROM classification_budgets WHERE day=%s', (day,)).fetchone()
            return row[0] if row else 0

    def reserve_classification_tokens(self, day, amount, limit):
        if amount <= 0 or amount > limit:
            return False
        # Separate committed connection: a later analysis rollback cannot refund an API attempt.
        import psycopg

        with psycopg.connect(self.url, autocommit=True, connect_timeout=5) as conn:
            row = conn.execute(
                'INSERT INTO classification_budgets(day,reserved_tokens) VALUES (%s,%s) '
                'ON CONFLICT(day) DO UPDATE SET reserved_tokens=classification_budgets.reserved_tokens+EXCLUDED.reserved_tokens '
                'WHERE classification_budgets.reserved_tokens+EXCLUDED.reserved_tokens<=%s RETURNING reserved_tokens',
                (day, amount, limit),
            ).fetchone()
        return row is not None

    def release_classification_tokens(self, day, amount):
        if amount <= 0:
            return
        import psycopg

        with psycopg.connect(self.url, autocommit=True, connect_timeout=5) as conn:
            conn.execute(
                'UPDATE classification_budgets SET reserved_tokens=reserved_tokens-%s '
                'WHERE day=%s AND reserved_tokens>=%s',
                (amount, day, amount),
            )

    def get(self, table, row_id):
        from psycopg import sql

        assert table in TABLES
        with self.connection() as conn:
            row = conn.execute(
                sql.SQL('SELECT payload FROM {} WHERE id=%s').format(sql.Identifier(table)),
                (row_id,),
            ).fetchone()
        return row[0] if row else None

    def list(self, table, session_id):
        from psycopg import sql

        assert table in TABLES
        with self.connection() as conn:
            rows = conn.execute(
                sql.SQL('SELECT payload FROM {} WHERE session_id=%s ORDER BY id').format(
                    sql.Identifier(table)
                ),
                (session_id,),
            ).fetchall()
        return [row[0] for row in rows]

    def atomic(self, scope, key, payload, action):
        from psycopg.types.json import Jsonb

        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        with self.pool.connection() as conn, conn.transaction():
            self.local.connection = conn
            try:
                # Serialize all writes in a session, including lifecycle transitions.
                conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (scope,))
                previous = conn.execute(
                    'SELECT fingerprint,response FROM idempotency WHERE scope=%s AND key=%s',
                    (scope, key),
                ).fetchone()
                if previous:
                    if previous[0] != fingerprint:
                        raise Conflict('Idempotency key was already used with different input')
                    return previous[1]
                result = action()
                conn.execute(
                    'INSERT INTO idempotency(scope,key,fingerprint,response) VALUES (%s,%s,%s,%s)',
                    (scope, key, fingerprint, Jsonb(result)),
                )
                return result
            finally:
                self.local.connection = None

    def search(self, query, filters, now, embedding=None):
        validate_embedding(embedding)
        # Access, activation, time, approval and known applicability precede limits in BOTH branches.
        version = self.corpus_version
        mode, candidate_limit = retrieval_settings(filters, version, embedding)
        predicates = [
            "payload->>'visibility'='demo'",
            "(payload->>'available_at')::timestamptz <= %s",
            'corpus_version=%s',
            "(payload->>'source_type'<>'kb' OR (payload->>'reviewed'='true' AND "
            "COALESCE(payload->>'approval_status','Approved')='Approved' AND COALESCE(payload->>'superseded_by','')=''))",
        ]
        params = [now, version]
        for key in ('application', 'category', 'environment', 'status', 'assignment_group'):
            if filters.get(key):
                predicate = f"lower(payload->>'{key}')=lower(%s)"
                if key == 'environment':
                    predicate = f"({predicate} OR (payload->>'source_type'='kb' AND payload->>'environment'='*'))"
                if key == 'status':
                    predicate = f"({predicate} OR payload->>'source_type'='kb')"
                predicates.append(predicate)
                params.append(filters[key])
        if filters.get('application_version'):
            predicates.append(
                "(payload->>'source_type'<>'kb' OR COALESCE(jsonb_array_length(payload->'applicable_versions'),0)=0 OR payload->'applicable_versions' ? %s)"
            )
            params.append(filters['application_version'])
        if filters.get('_excluded_source_ids'):
            predicates.append('NOT (id = ANY(%s))')
            params.append(filters['_excluded_source_ids'])
        for key, op in [('date_from', '>='), ('date_to', '<=')]:
            if filters.get(key):
                predicates.append(f"(payload->>'created_at')::date {op} %s::date")
                params.append(str(filters[key]))
        vector = json.dumps(embedding) if embedding is not None else None
        query_sql = (
            """WITH allowed AS MATERIALIZED (
          SELECT *, ts_rank_cd(search_text, query.terms) *
            CASE WHEN payload->>'source_type'='ticket' THEN
              1 + %s * ts_rank_cd(to_tsvector('english',
                COALESCE(substring(payload->>'text' FROM %s), '')), query.terms) / 0.1
            ELSE 1 END AS lexical,
            CASE WHEN %s::vector IS NULL OR embedding_model IS DISTINCT FROM %s THEN NULL ELSE 1-(embedding <=> %s::vector) END AS semantic
          FROM evidence_sources CROSS JOIN (SELECT to_tsquery('english', %s) AS terms) query WHERE """
            + ' AND '.join(predicates)
            + """
        ), lexical_ranked AS (
          SELECT id,row_number() OVER (PARTITION BY payload->>'source_type' ORDER BY lexical DESC,id) AS rank FROM allowed WHERE lexical>0
        ), semantic_ranked AS (
          SELECT id,row_number() OVER (PARTITION BY payload->>'source_type' ORDER BY semantic DESC,id) AS rank FROM allowed WHERE semantic>0.55
        ), lexical AS (SELECT * FROM lexical_ranked WHERE rank<=%s AND %s<>'dense'),
        semantic AS (SELECT * FROM semantic_ranked WHERE rank<=%s AND %s<>'lexical'),
        scored AS (SELECT a.payload,a.id,a.corpus_version,s.id IS NOT NULL AS semantic_match,
          (COALESCE(1.0/(60+l.rank),0)+COALESCE(1.0/(60+s.rank),0))*
          CASE WHEN a.payload->>'category'=%s THEN 1.03 ELSE 1 END *
          CASE WHEN a.payload->>'source_type'='ticket' AND a.payload->'resolution_success'='false'::jsonb
            THEN %s ELSE 1 END AS score
          FROM allowed a LEFT JOIN lexical l USING(id) LEFT JOIN semantic s USING(id)
          WHERE l.id IS NOT NULL OR s.id IS NOT NULL), grouped AS (
          SELECT *,row_number() OVER (PARTITION BY payload->>'source_type' ORDER BY score DESC,id) AS group_rank FROM scored
        ) SELECT payload,score,semantic_match,corpus_version FROM grouped WHERE group_rank<=5 ORDER BY score DESC,id"""
        )
        with self.connection() as conn:
            lexical_query = ' | '.join(sorted(tokens(query)))
            rows = conn.execute(
                query_sql,
                [
                    HISTORICAL_OBSERVATION_WEIGHT,
                    HISTORICAL_OBSERVATION,
                    vector,
                    EMBEDDING_MODEL,
                    vector,
                    lexical_query,
                    *params,
                    candidate_limit,
                    mode,
                    candidate_limit,
                    mode,
                    filters.get('_category_hint', ''),
                    UNSUCCESSFUL_HISTORY_WEIGHT,
                ],
            ).fetchall()
        return [
            ranked(row[0], row[1], query) | {'semantic_match': row[2], 'corpus_version': row[3]}
            for row in rows
        ]
