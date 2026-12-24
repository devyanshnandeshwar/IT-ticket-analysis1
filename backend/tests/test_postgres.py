"""Run against a disposable pgvector database through TEST_DATABASE_URL."""
import os
from concurrent.futures import ThreadPoolExecutor
from backend.tests.intake_fixture import Provider as IntakeProvider
from datetime import datetime, timezone
from uuid import uuid4

import pytest

URL = os.getenv('TEST_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='Set TEST_DATABASE_URL to a disposable pgvector database')


@pytest.fixture(scope='module')
def store():
    from backend.scripts.migrate import migrate
    from backend.scripts.seed import seed
    from backend.ticket_api.storage import PostgresStore
    migrate(URL)
    migrate(URL)  # Verify safe migration rerun.
    seed(URL)
    repository = PostgresStore(URL)
    yield repository
    repository.pool.close()


def test_durable_session_scoped_workflow(store):
    from fastapi.testclient import TestClient
    from backend.ticket_api.main import create_app
    from backend.ticket_api.storage import PostgresStore
    client = TestClient(create_app(store=store, provider=IntakeProvider()))
    token = client.post('/api/v1/sessions').json()['token']
    client.headers['Authorization'] = 'Bearer ' + token
    body = dict(title='VPN unavailable', description='Private sites are unreachable. The profile still lists the previous gateway.', application='Corporate Workspace', application_version='5.2', environment='prod')
    created = client.post('/api/v1/tickets', json=body, headers={'Idempotency-Key':'ticket-pg-001'})
    assert created.status_code == 201, created.text
    tid = created.json()['id']
    response = client.post(f'/api/v1/tickets/{tid}/analyses', json={}, headers={'Idempotency-Key':'analysis-pg-01'})
    assert response.status_code == 201, response.text
    assert response.json()['resolution_paths']
    second_store = PostgresStore(URL)
    try:
        reconnected = TestClient(create_app(store=second_store))
        reconnected.headers['Authorization'] = 'Bearer ' + token
        persisted = reconnected.get(f'/api/v1/tickets/{tid}').json()
        assert persisted == client.get(f'/api/v1/tickets/{tid}').json()
        assert persisted['created_at'] == created.json()['created_at']
        assert persisted['recommended_at'] is not None
        audit = reconnected.get(f"/api/v1/analyses/{response.json()['id']}/audit")
        assert audit.status_code == 200
        assert audit.json()['analysis']['kb_matches'][0]['version'] == '2025-12-18'
        reconnected.headers['Authorization'] = 'Bearer ' + reconnected.post('/api/v1/sessions').json()['token']
        assert reconnected.get(f'/api/v1/tickets/{tid}').status_code == 404
    finally:
        second_store.pool.close()


def test_concurrent_idempotency_and_rollback(store):
    from backend.ticket_api.storage import Conflict
    sid = str(uuid4())
    store.save('sessions', {'id':sid,'session_id':sid})
    calls = []
    def action():
        calls.append(1)
        return store.save('tickets', {'id':str(uuid4()),'session_id':sid})
    def invoke(_):
        return store.atomic(sid, 'concurrent-key', {'payload':'same'}, action)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(invoke, range(4)))
    assert len({r['id'] for r in results}) == 1
    assert len(calls) == 1
    with pytest.raises(Conflict):
        store.atomic(sid, 'concurrent-key', {'payload':'different'}, action)
    def broken():
        action()
        raise ValueError('rollback')
    with pytest.raises(ValueError):
        store.atomic(sid, 'failed-key', {}, broken)
    assert len(store.list('tickets',sid)) == 1


def test_filtered_lexical_and_vector_search(store, monkeypatch):
    now = datetime(2026,12,10,tzinfo=timezone.utc)
    hits = store.search('private sites previous gateway', {'application':'Corporate Workspace', 'environment':'prod'}, now)
    assert 'KB0001-W1' in {h['id'] for h in hits}
    assert any(h['source_type']=='ticket' for h in hits)
    assert store.search('private sites gateway', {'application':'nonexistent'}, now) == []
    assert store.search('private sites gateway', {'date_from':'2027-01-01'}, now) == []
    # A synthetic unit vector verifies the SQL branch/dimension contract, not embedding quality.
    vector = [1.0] + [0.0] * 1535
    import json
    with store.connection() as conn, conn.transaction(force_rollback=True), monkeypatch.context() as patch:
        patch.setattr(store.local, 'connection', conn, raising=False)
        conn.execute("UPDATE evidence_sources SET embedding=%s::vector, embedding_model='text-embedding-3-small' WHERE id='KB0001-W1'", (json.dumps(vector),))
        semantic = store.search('unmatchedword', {'_retrieval_mode':'fused'}, now, vector)
        assert semantic[0]['id'] == 'KB0001-W1'
        assert semantic[0]['semantic_match'] is True
        assert store.search('unmatchedword', {'application':'nonexistent'}, now, vector) == []


def test_retrieval_label_requires_semantic_contribution(store, monkeypatch):
    import json
    from backend.ticket_api.analysis import Analyzer
    from backend.ticket_api import retrieval as storage
    monkeypatch.setattr(storage,'retrieval_policy',lambda:{})
    vector = [1.0] + [0.0] * 1535
    class Provider(IntakeProvider):
        def embed(self, query):
            return vector
        def generate(self, *args):
            return {'recommendations': []}, 'test', 'fake'
    ticket = {'description': 'VPN private sites previous gateway', 'application': 'Corporate Workspace', 'environment': 'prod'}
    now = datetime(2026,12,10,tzinfo=timezone.utc)
    with store.connection() as conn, conn.transaction(force_rollback=True), monkeypatch.context() as patch:
        patch.setattr(store.local, 'connection', conn, raising=False)
        conn.execute("UPDATE evidence_sources SET embedding=NULL WHERE payload->>'application'='Corporate Workspace'")
        analyzer = Analyzer(store, Provider())
        lexical = analyzer.analyze(ticket, {}, now)
        assert lexical['kb_matches']
        assert lexical['retrieval_mode'] == 'lexical (no semantic matches)'
        conn.execute("UPDATE evidence_sources SET embedding=%s::vector,embedding_model='text-embedding-3-small' WHERE id='KB0001-W1'", (json.dumps(vector),))
        assert analyzer.analyze(ticket, {}, now)['retrieval_mode'] == 'hybrid'


def test_database_prevents_cross_session_link(store):
    import psycopg
    one, two = str(uuid4()), str(uuid4())
    for sid in (one,two):
        store.save('sessions', {'id':sid,'session_id':sid})
    ticket = store.save('tickets', {'id':str(uuid4()),'session_id':one})
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        store.save('analyses', {'id':str(uuid4()),'session_id':two,'ticket_id':ticket['id']})


def test_runtime_role_cannot_change_schema_or_evidence(store):
    import psycopg
    with store.connection() as conn, conn.transaction():
        conn.execute('SET LOCAL ROLE ticket_api')
        assert conn.execute('SELECT count(*) FROM evidence_sources').fetchone()[0]>=1048
        assert conn.execute('SELECT count(*) FROM tickets').fetchone()[0]>=0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute("DELETE FROM evidence_sources WHERE id='KB0001-W1'")


def test_concurrent_budget_is_global_and_survives_session_rollback(store):
    from datetime import date, timedelta
    day = (date(2100,1,1) + timedelta(days=uuid4().int % 100000)).isoformat()
    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda _: store.reserve_classification_tokens(day, 30, 100), range(8)))
        assert sum(results) == 3
        sid = str(uuid4())
        store.save('sessions', {'id':sid, 'session_id':sid})
        def broken():
            assert store.reserve_classification_tokens(day, 10, 100)
            raise ValueError('API attempt already made')
        with pytest.raises(ValueError):
            store.atomic(sid, 'budget-rollback', {}, broken)
        assert store.reserve_classification_tokens(day, 1, 100) is False
        with store.connection() as conn, conn.transaction():
            conn.execute('SET LOCAL ROLE ticket_api')
            assert conn.execute('SELECT reserved_tokens FROM classification_budgets WHERE day=%s', (day,)).fetchone()[0] == 100
        store.release_classification_tokens(day, 25)
        assert store.budget_usage(day) == 75
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda _: store.reserve_classification_tokens(day, 10, 100), range(5)))
        assert sum(results) == 2
        assert store.reserve_classification_tokens(day, 5, 100)
    finally:
        with store.connection() as conn:
            conn.execute('DELETE FROM classification_budgets WHERE day=%s', (day,))


def test_activation_excludes_stale_ids_and_applies_approval_before_limits(store,monkeypatch):
    from psycopg.types.json import Jsonb
    from backend.tests.test_evidence import source
    now=datetime(2026,12,10,tzinfo=timezone.utc)
    with store.connection() as conn,conn.transaction(force_rollback=True),monkeypatch.context() as patch:
        patch.setattr(store.local,'connection',conn,raising=False)
        active=conn.execute('SELECT version FROM active_evidence_corpus WHERE singleton').fetchone()[0]
        for i in range(8):
            item=source(id=f'approval-test-{i}',title='approvalgate vpn',approval_status='Draft')
            conn.execute('INSERT INTO evidence_sources(corpus_version,id,payload) VALUES (%s,%s,%s)',(active,item['id'],Jsonb(item)))
        item=source(id='stale-only',title='staleonlytoken')
        conn.execute('INSERT INTO evidence_sources(corpus_version,id,payload) VALUES (%s,%s,%s)',('legacy',item['id'],Jsonb(item)))
        assert store.search('staleonlytoken',{},now)==[]
        assert store.search('approvalgate',{},now)==[]


def test_history_prefers_capacity_incident_over_same_symptom_with_wrong_cause(store):
    from backend.ticket_api.analysis import Analyzer

    result = Analyzer(store, IntakeProvider(category='Platform', subcategory='Storage')).analyze({
        'title': 'Team drive rejects writes at the storage limit',
        'description': 'Saving a file fails in the shared workspace. The storage gauge reads 100 percent used, '
                       'with zero bytes remaining in our allocation.',
        'application': 'Engineering Workspace',
        'environment': 'prod',
        'application_version': '5.2',
    }, {}, datetime(2026, 12, 24, tzinfo=timezone.utc))

    assert result['ticket_matches'][0]['id'] == 'INC0100924'
