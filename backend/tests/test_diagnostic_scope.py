from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from backend.tests.intake_fixture import Provider
from backend.tests.test_evidence import source
from backend.ticket_api.analysis import Analyzer
from backend.ticket_api.main import create_app
from backend.ticket_api.storage import MemoryStore

NOW = datetime(2026, 12, 24, tzinfo=timezone.utc)
ARTICLE = source(
    diagnostic_clue='the profile still lists the previous gateway',
    diagnostic_question='Does the profile still list the previous gateway?',
    steps=['Import the approved gateway profile.', 'Verify access.'],
)
INCIDENT = dict(
    title='VPN connection fails', description='Our VPN settings still point to the retired endpoint.',
    application='VPN', environment='prod',
)

def analyze(description, provider=None, article=ARTICLE, **context):
    return Analyzer(MemoryStore(sources=[article]), provider).analyze(
        INCIDENT | {'description': description} | context, {}, NOW,
    )


@pytest.mark.parametrize('fact_index', [2, 123])
def test_semantic_match_uses_ticket_fact_index_and_approved_steps(fact_index):
    provider = Provider(scope='supported', diagnostic_checks={
        'KB-VPN': {'status': 'confirmed', 'fact_index': fact_index},
    })
    result = analyze(INCIDENT['description'], provider)
    if fact_index == 2:
        assert result['diagnostic_checks'][0]['ticket_excerpt'] == INCIDENT['description']
        assert result['disposition'] == 'review'
        assert result['questions'] == result['classification']['priority_assessment']['missing_information']
        path, = result['resolution_paths']
        assert path['requires_human_review']
        assert [step['text'] for step in path['steps']] == ARTICLE['steps']
        assert path['steps'][0]['evidence'][0]['source_version'] == ARTICLE['version']
    else:
        assert not result['resolution_paths']
        assert result['diagnostics'][0]['source_id'] == 'KB-VPN'


def test_invalid_intake_citation_blocks_retrieval_and_priority():
    text = INCIDENT['description']
    provider = Provider(scope='supported', evidence_ids=['fabricated'], diagnostic_checks={
        'KB-VPN': {'status': 'confirmed', 'fact_index': 2},
    }, priority_signals={
        'impact': {'level': 'high', 'ticket_excerpt': 'All staff are blocked.'},
        'urgency': {'level': 'high', 'ticket_excerpt': 'No workaround exists and work must resume now.'},
    })
    result = analyze(text, provider, business_context='All staff are blocked. No workaround exists and work must resume now.')
    assert result['classification']['validation_issue'] == 'citation_reference'
    assert result['classification']['priority'] is None
    assert result['scope'] == 'pending_review'
    assert not result['resolution_paths']
    assert 'fabricated' not in result['classification']['evidence_ids']


@pytest.mark.parametrize('description', [
    'VPN fails. The profile still lists the previous gateway. We already imported the approved gateway profile twice and both retries failed.',
    'An old note says the profile still lists the previous gateway. That statement is false for this VPN incident.',
])
def test_failed_or_retracted_diagnostic_overrides_yes_and_model(description):
    provider = Provider(scope='supported', diagnostic_checks={
        'KB-VPN': {'status': 'confirmed', 'fact_index': 3},
    })
    result = analyze(description, provider, diagnostic_answers={'KB-VPN': 'yes'})
    assert not result['resolution_paths']


def test_unrelated_negation_does_not_block_confirmed_diagnostic():
    result = analyze('Staff cannot access the VPN. The profile still lists the previous gateway.', Provider())
    assert result['resolution_paths']


def test_relevant_question_cannot_be_replaced_by_an_unrelated_article():
    store = MemoryStore(sources=[
        ARTICLE,
        source(id='KB-PRINT', title='VPN printer queue', text='VPN connection fails in a print queue',
               category='Endpoint', subcategory='Printing', diagnostic_clue='the printer displays a tray warning',
               diagnostic_question='Does the printer display a tray warning?'),
    ])
    result = Analyzer(store, Provider()).analyze(INCIDENT, {}, NOW)
    assert [d['source_id'] for d in result['diagnostics']] == ['KB-VPN']


def test_model_scope_blocks_even_a_keyword_match_and_out_of_scope_can_have_priority():
    invalid = Provider(scope='invalid_request', category='unknown', subcategory='unknown',
                       ticket_excerpt='', needs_clarification=True)
    result = analyze('VPN server cannot eat pizza.', invalid, impact='high', urgency='high')
    assert result['disposition'] == 'unsupported' and result['scope_message']
    assert result['classification']['priority'] is None
    assert not (result['kb_matches'] or result['ticket_matches'] or result['resolution_paths'])
    assert not result['questions']
    outside = Provider(scope='out_of_scope', category='unknown', subcategory='unknown',
                       ticket_excerpt='The turnstiles are jammed', needs_clarification=True)
    result = analyze('The turnstiles are jammed', outside, impact='high', urgency='high')
    assert result['scope'] == 'out_of_scope' and result['classification']['priority'] == 'P1'
    assert not result['resolution_paths']


@pytest.mark.parametrize('text', ["My computer cant eat pizza", "My computer doesn't work. Please help."])
def test_assisted_api_abstains_on_vague_intake_with_provider_offline(text):
    with TestClient(create_app(store=MemoryStore(), clock=lambda: NOW)) as client:
        token = client.post('/api/v1/sessions').json()['token']
        client.headers['Authorization'] = f'Bearer {token}'
        intake = client.post('/api/v1/tickets', json=dict(title='Computer problem', description=text),
                             headers={'Idempotency-Key': 'vague-intake'})
        result = client.post(f'/api/v1/tickets/{intake.json()["id"]}/analyses', json={},
                             headers={'Idempotency-Key': 'vague-analysis'}).json()
        assert result['scope'] == ('invalid_request' if 'pizza' in text else 'needs_information')
        assert result['scope_message']
        assert result['classification']['category'] == 'unknown'
        assert result['classification']['priority'] is None
        assert not (result['kb_matches'] or result['ticket_matches'] or result['resolution_paths'])


@pytest.mark.parametrize(('description', 'expected'), [
    ('Others cannot hear my microphone. The OS privacy panel lists access as denied.', True),
    ('Others cannot hear my microphone. The OS privacy panel lists access as denied. That statement is false.', False),
])
def test_denied_permission_is_a_diagnostic_fact_unless_the_reporter_retracts_it(description, expected):
    article = source(
        category='Endpoint', subcategory='Audio', application='Meetings',
        title='Enable microphone access', text='Others cannot hear the microphone',
        diagnostic_clue='the OS privacy panel lists access as denied',
        diagnostic_question='Does the OS privacy panel list access as denied?',
        steps=['Allow microphone access for the approved meeting client.'],
    )
    result = Analyzer(MemoryStore(sources=[article]), Provider(category='Endpoint', subcategory='Audio')).analyze(
        {'description': description, 'application': 'Meetings', 'environment': 'prod'}, {}, NOW,
    )
    assert bool(result['resolution_paths']) is expected
