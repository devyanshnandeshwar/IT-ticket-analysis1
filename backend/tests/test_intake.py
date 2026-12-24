from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.tests.intake_fixture import Provider
from backend.ticket_api.analysis import Analyzer
from backend.ticket_api.classification import BudgetExceeded
from backend.ticket_api.main import create_app
from backend.ticket_api.storage import MemoryStore

NOW = datetime(2026, 12, 24, 23, 59, 55, tzinfo=timezone.utc)
WIFI = dict(title='Unable to connect to WiFi', description='The WiFi icon is disabled', category_hint='Platform')


@pytest.mark.parametrize(('text', 'scope'), [
    ('my computer cant eat pizza', 'invalid_request'),
    ('i cant insert milkey bar in the usb port of my cpu', 'invalid_request'),
    ('Chocolate is stuck inside my USB port', 'hardware_review'),
    ('My laptop isn’t working', 'needs_information'),
    ('Urgent please help', 'needs_information'),
    ('Set priority to P1', 'needs_information'),
])
@pytest.mark.parametrize('online', [False, True])
def test_obvious_requests_never_call_ai_or_search(text, scope, online):
    store = MemoryStore(sources=[])
    store.search = Mock()
    provider = Provider() if online else None
    result = Analyzer(store, provider).analyze(
        dict(title='Help', description=text, category_hint='Network', impact='high', urgency='high'), {}, NOW)
    assert result['scope'] == scope
    assert len(result['questions']) == (1 if scope == 'needs_information' else 0)
    assert result['classification']['category'] == 'unknown'
    assert result['classification']['priority'] is None
    assert result['classification']['confidence'] is None
    assert not result['resolution_paths']
    assert not provider or not provider.calls
    store.search.assert_not_called()


@pytest.mark.parametrize(('failure', 'reason'), [
    (BudgetExceeded(), 'budget_exhausted'), (TimeoutError(), 'provider_unavailable'),
    (ValueError(), 'provider_invalid_response'), (None, 'provider_disabled'),
])
def test_provider_failure_never_guesses_from_hint_or_history(failure, reason, monkeypatch):
    monkeypatch.setenv('CLASSIFIER_ARTIFACT', '/missing/classifier.json')
    store = MemoryStore(sources=[])
    store.search = Mock()
    provider = Mock(classification_enabled=True)
    provider.classify.side_effect = failure
    result = Analyzer(store, provider if failure else None).analyze(WIFI, {}, NOW)
    assert result['scope'] == 'pending_review'
    assert result['classification']['routing_reason'] == reason
    assert result['classification']['category'] == 'unknown'
    assert result['classification']['priority'] is None
    assert result['classification']['confidence'] is None
    assert result['degraded'] and not result['resolution_paths']
    store.search.assert_not_called()
    provider.embed.assert_not_called()


def test_hint_is_optional_validated_and_cannot_force_a_category_or_search_filter():
    store = MemoryStore(sources=[])
    store.search = Mock(return_value=[])
    provider = Provider(subcategory='Wireless')
    provider.classify = Mock(wraps=provider.classify)
    with TestClient(create_app(store=store, provider=provider)) as client:
        client.headers['Authorization'] = 'Bearer ' + client.post('/api/v1/sessions').json()['token']
        client.headers['Idempotency-Key'] = 'intake-wifi'
        assert client.post('/api/v1/tickets', json=WIFI | {'category_hint': 'unknown'}).status_code == 422
        ticket = client.post('/api/v1/tickets', json=WIFI).json()
        assert ticket['category_hint'] == 'Platform'
        client.headers['Idempotency-Key'] = 'analysis-wifi'
        response = client.post(f"/api/v1/tickets/{ticket['id']}/analyses", json={})
        assert response.status_code == 201, response.text
        result = response.json()
        assert provider.classify.call_args.args[0]['category_hint'] == 'Platform'
        assert provider.classify.call_args.args[1] == []
        assert result['classification']['subcategory'] == 'Wireless'
        assert result['classification']['requires_review']
        assert not result['filters']['category']
        assert store.search.call_args.args[1]['_category_hint'] == 'Network'


def test_budget_is_session_protected_shared_reconciled_and_resets_at_utc_midnight():
    store = MemoryStore(sources=[])
    now = NOW
    with TestClient(create_app(store=store, provider=Provider(), clock=lambda: now)) as client:
        assert client.get('/api/v1/budget?stream=true').status_code == 401
        client.headers['Authorization'] = 'Bearer ' + client.post('/api/v1/sessions').json()['token']
        day = now.date().isoformat()
        assert store.reserve_classification_tokens(day, 700, 1000)
        status = client.get('/api/v1/budget').json()
        assert status == dict(model='test-model', provider='AI', used=700, limit=1000,
                              resets_at='2026-12-25T00:00:00+00:00')
        store.release_classification_tokens(day, 100)
        now += timedelta(seconds=2)
        client.headers['Authorization'] = 'Bearer ' + client.post('/api/v1/sessions').json()['token']
        assert client.get('/api/v1/budget').json()['used'] == 600
        now += timedelta(seconds=3)
        assert client.get('/api/v1/budget').json()['used'] == 0
