import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from openai import OpenAI

from backend.ticket_api.classification import BudgetExceeded, load_taxonomy
from backend.ticket_api.provider import OpenAIProvider
from backend.ticket_api.storage import MemoryStore


def configured(monkeypatch, handler):
    monkeypatch.setenv('ENABLE_OPENAI_CLASSIFICATION', 'true')
    monkeypatch.setenv('OPENAI_CLASSIFICATION_MODEL', 'test-classifier')
    monkeypatch.setenv('CLASSIFICATION_DAILY_TOKEN_BUDGET', '100000')
    monkeypatch.delenv('OPENAI_CLASSIFICATION_REASONING_EFFORT', raising=False)
    client = OpenAI(api_key='test-only', base_url='https://test.invalid/v1', max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    return OpenAIProvider(client=client)


def decision_response(status='completed'):
    decision = dict(scope='supported', category='Network', subcategory='VPN', confidence=0.8, evidence_ids=[],
                    ticket_excerpt='VPN connection', needs_clarification=False, missing_information=[],
                    explanation='The ticket describes a VPN connection failure.', priority_signals=None)
    return dict(id='resp_test', object='response', created_at=1, status=status, model='test-classifier',
                output=[{'id': 'msg_test', 'type': 'message', 'role': 'assistant', 'status': 'completed',
                         'content': [{'type': 'output_text', 'text': json.dumps(decision), 'annotations': []}]}],
                usage={'input_tokens': 100, 'output_tokens': 60, 'total_tokens': 160})


def test_structured_request_is_bounded_and_usage_is_recorded(monkeypatch):
    requests = []
    def handler(request):
        requests.append(json.loads(request.content))
        assert request.url.path == '/v1/responses'
        return httpx.Response(200, json=decision_response())
    provider = configured(monkeypatch, handler)
    store = MemoryStore(sources=[])
    result = provider.classify(
        {'description': 'VPN connection failed', 'business_context': 'A team is blocked.', 'root_cause_id': 'gold-secret'},
        [], load_taxonomy(), store.reserve_classification_tokens, store.release_classification_tokens,
    )
    payload = requests[0]
    assert payload['max_output_tokens'] == 1200
    assert payload['store'] is False
    assert payload['text']['format']['strict'] is True
    assert 'gold-secret' not in json.dumps(payload)
    assert payload['text']['format']['schema']['properties']['category']['enum']
    schema = payload['text']['format']['schema']
    assert set(schema['required']) == set(schema['properties'])
    assert 'diagnostic_checks' not in schema['properties']
    assert 'DiagnosticCheck' not in schema['$defs']
    assert schema['$defs']['PrioritySignals']['required'] == ['impact', 'urgency']
    assert schema['$defs']['PrioritySignal']['required'] == ['level', 'fact_index']
    assert json.loads(payload['input'][1]['content'])['ticket_facts']['2'] == 'A team is blocked.'
    assert result['usage']['input_tokens'] == 100
    assert result['usage']['reserved_tokens'] > 160
    assert list(store.classification_budgets.values()) == [160]
    assert len(requests) == 1
    assert provider.enable_resolution_generation is False


def test_exhausted_budget_makes_no_network_call(monkeypatch):
    calls = []
    provider = configured(monkeypatch, lambda request: calls.append(request))
    with pytest.raises(BudgetExceeded):
        provider.classify({'description': 'VPN'}, [], load_taxonomy(), lambda *args: False)
    assert calls == []


def test_incomplete_response_and_auth_failure_are_not_retried(monkeypatch):
    for status in (200, 401):
        calls = []
        def handler(request):
            calls.append(request)
            return httpx.Response(status, json=decision_response('incomplete') if status == 200 else {'error': {'message': 'test denial'}})
        provider = configured(monkeypatch, handler)
        store = MemoryStore(sources=[])
        with pytest.raises(Exception):
            provider.classify({'description': 'VPN'}, [], load_taxonomy(),
                              store.reserve_classification_tokens, store.release_classification_tokens)
        assert next(iter(store.classification_budgets.values())) > 160
        assert len(calls) == 1


def test_concurrent_memory_reservations_cannot_exceed_limit():
    store = MemoryStore(sources=[])
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: store.reserve_classification_tokens('2026-12-10', 30, 100), range(8)))
    assert sum(results) == 3
    assert store.classification_budgets['2026-12-10'] == 90



def test_structured_diagnostics_require_a_decision_for_each_candidate(monkeypatch):
    from backend.tests.test_evidence import source

    def handler(request):
        payload = json.loads(request.content)
        schema = payload['text']['format']['schema']
        assert schema['required'] == ['KB-VPN', 'KB-ANOTHER']
        assert not schema['additionalProperties']
        content = json.loads(payload['input'][1]['content'])
        assert content['ticket_facts']['1'] == 'VPN connection failed.'
        assert set(content['diagnostic_cards']) == {'KB-VPN', 'KB-ANOTHER'}
        assert 'taxonomy' not in content
        response = decision_response()
        response['output'][0]['content'][0]['text'] = json.dumps({
            'KB-VPN': {'status': 'confirmed', 'fact_index': 1},
            'KB-ANOTHER': {'status': 'irrelevant', 'fact_index': None},
        })
        return httpx.Response(200, json=response)

    provider = configured(monkeypatch, handler)
    evidence = [source(), source(id='KB-ANOTHER')]
    result, usage = provider.diagnose({'description': 'VPN connection failed.'}, evidence,
                                      lambda *args: True, None)
    assert result['KB-VPN'].fact_index == 1
    assert usage['output_tokens'] == 60


def test_priority_references_use_only_current_ticket_facts(monkeypatch):
    def handler(request):
        payload = json.loads(request.content)
        content = json.loads(payload['input'][1]['content'])
        assert content['ticket']['category_hint'] == 'Platform'
        assert content['evidence'] == []
        response = decision_response()
        output = response['output'][0]['content'][0]
        decision = json.loads(output['text'])
        decision['priority_signals'] = {
            'impact': {'level': 'medium', 'fact_index': 2},
            'urgency': {'level': 'low', 'fact_index': 999},
        }
        output['text'] = json.dumps(decision)
        return httpx.Response(200, json=response)

    provider = configured(monkeypatch, handler)
    result = provider.classify({'description': 'VPN connection failed.', 'category_hint': 'Platform',
                                'business_context': 'One team is blocked.'}, [], load_taxonomy(), lambda *args: True)
    assert result['priority_signals']['impact']['ticket_excerpt'] == 'One team is blocked.'
    assert result['priority_signals']['urgency'] is None
