from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient


def app_client():
    from backend.ticket_api.main import create_app
    from backend.ticket_api.storage import MemoryStore
    store = MemoryStore()
    now = [datetime(2026, 12, 10, tzinfo=timezone.utc)]
    app = create_app(store=store, clock=lambda: now[0])
    client = TestClient(app)
    token = client.post('/api/v1/sessions').json()['token']
    client.headers['Authorization'] = f'Bearer {token}'
    return client, store, now


def create_ticket(client, key='ticket-key-0001', **kwargs):
    payload = dict(title='VPN issue', description='VPN cannot connect with error 809', application='VPN',
                   environment='prod', impact='low', urgency='medium', handling_mode='assisted') | kwargs
    return client.post('/api/v1/tickets', json=payload, headers={'Idempotency-Key': key})


def test_create_is_idempotent_and_changed_payload_conflicts():
    c, _, _ = app_client()
    first = create_ticket(c)
    assert first.status_code == 201
    assert create_ticket(c).json() == first.json()
    assert create_ticket(c, description='Different issue').status_code == 409
    assert len(c.get('/api/v1/tickets').json()['items']) == 1


def test_sessions_isolate_ticket_analysis_and_audit():
    c, _, _ = app_client()
    ticket = create_ticket(c).json()
    run = c.post(f"/api/v1/tickets/{ticket['id']}/analyses", json={},
                 headers={'Idempotency-Key': 'analysis-key-001'}).json()
    other = c.post('/api/v1/sessions').json()['token']
    c.headers['Authorization'] = f'Bearer {other}'
    assert c.get(f"/api/v1/tickets/{ticket['id']}").status_code == 404
    assert c.get(f"/api/v1/analyses/{run['analysis_id']}/audit").status_code == 404
    assert c.get('/api/v1/tickets').json()['items'] == []


def test_feedback_validates_target_and_never_resolves_ticket():
    c, _, now = app_client()
    t = create_ticket(c).json()
    r = c.post(f"/api/v1/tickets/{t['id']}/analyses", json={},
               headers={'Idempotency-Key': 'analysis-key-001'}).json()
    url = f"/api/v1/analyses/{r['analysis_id']}/feedback"
    assert c.post(url, json={'target_type': 'path', 'target_id': 'invented', 'verdict': 'useful'},
                  headers={'Idempotency-Key': 'feedback-key-01'}).status_code == 422
    assert c.post(url, json={'target_type': 'classification', 'target_id': 'classification', 'verdict': 'useful'},
                  headers={'Idempotency-Key': 'feedback-key-02'}).status_code == 201
    assert c.get(f"/api/v1/tickets/{t['id']}").json()['resolved_at'] is None
    now[0] += timedelta(minutes=5)
    out = {'event': 'resolved', 'verification_note': 'Verified the synthetic VPN now connects.', 'simulated': True}
    url = f"/api/v1/tickets/{t['id']}/outcomes"
    assert c.post(url, json=out, headers={'Idempotency-Key': 'outcome-key-001'}).status_code == 201
    assert c.post(url, json=out, headers={'Idempotency-Key': 'outcome-key-001'}).status_code == 201
    metrics = c.get('/api/v1/metrics').json()
    assert metrics['cohorts']['assisted']['resolved'] == 1
    assert metrics['cohorts']['assisted']['mttr_seconds'] == 300
    now[0] += timedelta(minutes=1)
    assert c.post(url, json=out | {'event': 'reopened'}, headers={'Idempotency-Key': 'outcome-key-002'}).status_code == 201
    assert c.get('/api/v1/metrics').json()['cohorts']['assisted']['resolved'] == 0
    now[0] += timedelta(minutes=4)
    c.post(url, json=out, headers={'Idempotency-Key': 'outcome-key-003'})
    assert c.get('/api/v1/metrics').json()['cohorts']['assisted']['mttr_seconds'] == 600


def test_manual_mode_does_not_generate_and_missing_priority_is_null():
    c, _, _ = app_client()
    t = create_ticket(c, handling_mode='manual', impact=None, urgency=None).json()
    assert c.post(f"/api/v1/tickets/{t['id']}/analyses", json={}, headers={'Idempotency-Key': 'analysis-key-001'}).status_code == 409
    assert c.get('/api/v1/search', params={'q': 'VPN error 809'}).status_code == 200
    assert c.get('/api/v1/metrics').json()['improvement_percent'] is None


def test_reanalysis_preserves_ticket_creation_and_records_one_lifecycle():
    c, _, now = app_client()
    t = create_ticket(c).json()
    now[0] += timedelta(minutes=1)
    url = f"/api/v1/tickets/{t['id']}/analyses"
    first = c.post(url, json={}, headers={'Idempotency-Key': 'analysis-key-001'})
    again = c.post(url, json={}, headers={'Idempotency-Key': 'analysis-key-001'})
    assert first.json() == again.json()
    c.post(url, json={}, headers={'Idempotency-Key': 'analysis-key-002'})
    assert c.get(f"/api/v1/tickets/{t['id']}").json()['created_at'] == t['created_at']
    assert c.get('/api/v1/metrics').json()['cohorts']['assisted']['total'] == 1


def test_anonymous_reads_and_invalid_input_are_rejected():
    c, _, now = app_client()
    assert create_ticket(c, description='   ').status_code == 422
    assert c.get('/api/v1/search', params={'q': 'vpn', 'date_from': '2026-12-11', 'date_to': '2026-12-01'}).status_code == 422
    now[0] += timedelta(days=2)
    assert c.get('/api/v1/tickets').status_code == 401
    c.headers.pop('Authorization')
    assert c.get('/api/v1/tickets').status_code == 401


def test_context_update_preserves_lifecycle_and_snapshot():
    c, _, _ = app_client()
    ticket = create_ticket(c).json()
    url=f"/api/v1/tickets/{ticket['id']}"
    before=c.post(url+'/analyses',json={},headers={'Idempotency-Key':'snapshot-before'}).json()
    context={'application':'Corporate Workspace','application_version':'5.2','environment':'prod','impact':'high','urgency':'medium'}
    updated=c.post(url+'/context',json=context,headers={'Idempotency-Key':'context-update-01'})
    assert updated.status_code==200
    assert updated.json()['created_at']==ticket['created_at']
    audit=c.get(f"/api/v1/analyses/{before['id']}/audit").json()
    assert audit['analysis']['input_snapshot']['application']=='VPN'
    assert audit['ticket']['application']=='Corporate Workspace'


def test_redaction_covers_metadata_feedback_and_outcome_notes():
    c, _, _ = app_client()
    t=create_ticket(c,application='user@example.com',description='VPN error 809 password: supersecret').json()
    assert 'supersecret' not in str(t) and 'user@example.com' not in str(t)
    run=c.post(f"/api/v1/tickets/{t['id']}/analyses",json={},headers={'Idempotency-Key':'redact-analysis'}).json()
    c.post(f"/api/v1/analyses/{run['id']}/feedback",json={'target_type':'classification','target_id':'classification','verdict':'incorrect','comment':'Contact user@example.com'},headers={'Idempotency-Key':'redact-feedback'})
    c.post(f"/api/v1/tickets/{t['id']}/outcomes",json={'event':'resolved','verification_note':'Verified for user@example.com','simulated':True},headers={'Idempotency-Key':'redact-outcome'})
    audit=c.get(f"/api/v1/analyses/{run['id']}/audit").json()
    assert 'user@example.com' not in str(audit)


def test_health_fails_when_no_evidence_is_available():
    from backend.ticket_api.main import create_app
    from backend.ticket_api.storage import MemoryStore
    c=TestClient(create_app(store=MemoryStore(sources=[])))
    assert c.get('/health').status_code==503


def test_classification_reviews_preserve_internal_ids_and_redact_notes(monkeypatch):
    from uuid import UUID

    from backend.ticket_api import main

    identifiers = iter(UUID(f'12345678-1234-4234-8234-{n:012d}') for n in range(3))
    monkeypatch.setattr(main, 'uuid4', lambda: next(identifiers))
    client, store, _ = app_client()
    ticket = create_ticket(client).json()
    analysis = client.post(f"/api/v1/tickets/{ticket['id']}/analyses", json={},
                           headers={'Idempotency-Key': 'analysis-review-ids'}).json()
    url = f"/api/v1/analyses/{analysis['id']}/classification-reviews"
    response = client.post(url, json={
        'decision': 'corrected', 'category': 'Endpoint', 'subcategory': 'Printing',
        'note': 'Confirmed with analyst@example.com',
    }, headers={'Idempotency-Key': 'review-internal-ids'})
    assert response.status_code == 201, response.text
    review = response.json()
    assert review['id'] == '12345678-1234-4234-8234-000000000002'
    assert review['analysis_id'] == analysis['id']
    assert review['ticket_id'] == ticket['id']
    assert review['session_id'] == analysis['session_id']
    assert review['comment'] == 'Confirmed with [EMAIL]'
    assert store.get('feedback', review['id']) == review
    assert client.get(url).json()['items'] == [review]
    audit = client.get(f"/api/v1/analyses/{analysis['id']}/audit").json()
    assert audit['feedback'] == [review]


def test_classification_reviews_preserve_predictions_and_validate_taxonomy():
    c, _, _ = app_client()
    t = create_ticket(c).json()
    original = c.post(f"/api/v1/tickets/{t['id']}/analyses", json={},
                      headers={'Idempotency-Key': 'analysis-review-001'}).json()
    url = f"/api/v1/analyses/{original['id']}/classification-reviews"
    body = {'decision': 'corrected', 'category': 'Endpoint', 'subcategory': 'Printing',
            'note': 'The analyst verified a print queue failure.'}
    response = c.post(url, json=body, headers={'Idempotency-Key': 'classification-review-001'})
    assert response.status_code == 201, response.text
    assert c.post(url, json=body, headers={'Idempotency-Key': 'classification-review-001'}).json() == response.json()
    assert c.post(url, json=body | {'category': 'Network'},
                  headers={'Idempotency-Key': 'classification-review-002'}).status_code == 422
    assert len(c.get(url).json()['items']) == 1
    audit = c.get(f"/api/v1/analyses/{original['id']}/audit").json()
    assert audit['analysis']['classification'] == original['classification']
    assert audit['feedback'][0]['confirmed_classification'] == {'category': 'Endpoint', 'subcategory': 'Printing'}
    assert audit['ticket']['resolved_at'] is None
    other = c.post('/api/v1/sessions').json()['token']
    c.headers['Authorization'] = 'Bearer ' + other
    assert c.get(url).status_code == 404
    assert c.post(url, json=body, headers={'Idempotency-Key': 'classification-review-003'}).status_code == 404


def test_classification_api_retry_calls_provider_once_without_knowledge_articles():
    from backend.ticket_api.main import create_app
    from backend.ticket_api.storage import MemoryStore
    from backend.tests.test_classification import Provider
    provider = Provider()
    client = TestClient(create_app(store=MemoryStore(sources=[]), provider=provider))
    client.headers['Authorization'] = 'Bearer ' + client.post('/api/v1/sessions').json()['token']
    ticket = create_ticket(client).json()
    url = f"/api/v1/tickets/{ticket['id']}/analyses"
    headers = {'Idempotency-Key': 'classification-idempotent'}
    first = client.post(url, json={}, headers=headers)
    assert first.status_code == 201
    assert client.post(url, json={}, headers=headers).json() == first.json()
    assert provider.calls == 1
    assert first.json()['classification']['route'] == 'openai'
    assert first.json()['classification']['requires_review']
    assert not first.json()['resolution_paths']
