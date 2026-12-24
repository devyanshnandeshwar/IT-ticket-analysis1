from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from backend.tests.test_classification import Provider
from backend.ticket_api.main import create_app
from backend.ticket_api.priority import assess_priority
from backend.ticket_api.storage import MemoryStore

FACTS = 'All staff are blocked from working. No workaround is available and work must resume now.'
SIGNALS = {
    'impact': {'level': 'high', 'ticket_excerpt': 'All staff are blocked from working.'},
    'urgency': {
        'level': 'high',
        'ticket_excerpt': 'No workaround is available and work must resume now.',
    },
}


def test_priority_requires_current_incident_facts_and_preserves_confirmed_context():
    ticket = {'description': 'VPN connection fails', 'business_context': FACTS}
    result = assess_priority(ticket, SIGNALS)
    assert result['priority'] == 'P1'
    assert result['status'] == 'suggested'
    assert result['requires_review'] is True
    assert result['excerpts']['impact'] in FACTS
    confirmed = assess_priority(ticket | {'impact': 'low', 'urgency': 'low'}, SIGNALS)
    assert confirmed['priority'] == 'P4'
    assert confirmed['status'] == 'confirmed_context'
    assert confirmed['requires_review'] is False
    assert confirmed['sources'] == dict(impact='confirmed_context', urgency='confirmed_context')


@pytest.mark.parametrize(
    'signals',
    [
        None,
        SIGNALS,
        {
            'impact': {'level': 'critical', 'ticket_excerpt': 'VPN connection fails'},
            'urgency': {'level': 'high', 'ticket_excerpt': 'not in the current incident'},
        },
    ],
)
def test_missing_or_ungrounded_signals_never_invent_priority(signals):
    result = assess_priority({'description': 'VPN connection fails'}, signals)
    assert result['priority'] is None
    assert result['status'] == 'needs_information'
    assert len(result['missing_information']) == 2


def test_partial_context_only_requests_the_missing_dimension():
    result = assess_priority({'description': 'VPN fails', 'impact': 'high'})
    assert result['impact'] == 'high'
    assert result['urgency'] is None
    assert result['priority'] is None
    assert len(result['missing_information']) == 1
    assert 'workaround' in result['missing_information'][0]


def client(provider=None):
    store = MemoryStore()
    app = create_app(
        store=store, provider=provider, clock=lambda: datetime(2026, 12, 11, tzinfo=timezone.utc)
    )
    c = TestClient(app)
    token = c.post('/api/v1/sessions').json()['token']
    c.headers['Authorization'] = f'Bearer {token}'
    return c, store


def test_intake_requires_only_title_and_description_and_rejects_priority_input():
    c, _ = client()
    for body in (
        {'title': 'VPN issue'},
        {'description': 'VPN fails'},
        {'title': '   ', 'description': 'VPN fails'},
        {'title': 'VPN issue', 'description': 'VPN fails', 'priority': 'P1'},
    ):
        assert (
            c.post(
                '/api/v1/tickets', json=body, headers={'Idempotency-Key': 'invalid-intake'}
            ).status_code
            == 422
        )
    result = c.post(
        '/api/v1/tickets',
        json={'title': 'VPN issue', 'description': 'VPN fails'},
        headers={'Idempotency-Key': 'minimal-intake'},
    )
    assert result.status_code == 201
    ticket = result.json()
    assert ticket['impact'] is None and ticket['urgency'] is None
    assert ticket['business_context'] == ''
    analysis = c.post(
        f'/api/v1/tickets/{ticket["id"]}/analyses',
        json={},
        headers={'Idempotency-Key': 'minimal-analysis'},
    ).json()
    assert analysis['classification']['priority'] is None
    assert analysis['classification']['priority_assessment']['status'] == 'needs_information'


def test_rag_suggests_priority_without_severity_inputs_and_keeps_audit_history():
    provider = Provider(priority_signals=SIGNALS)
    c, _ = client(provider)
    ticket = c.post(
        '/api/v1/tickets',
        json={
            'title': 'VPN issue',
            'description': 'VPN connection fails',
            'business_context': FACTS + ' Contact analyst@example.com.',
        },
        headers={'Idempotency-Key': 'context-intake'},
    ).json()
    assert '[EMAIL]' in ticket['business_context']
    url = f'/api/v1/tickets/{ticket["id"]}'
    original = c.post(
        url + '/analyses', json={}, headers={'Idempotency-Key': 'rag-priority-analysis'}
    ).json()
    assert original['classification']['priority'] == 'P1'
    assert original['classification']['priority_assessment']['requires_review'] is True
    assert original['input_snapshot']['impact'] is None
    assert original['input_snapshot']['urgency'] is None
    assert (
        c.post(
            url + '/analyses', json={}, headers={'Idempotency-Key': 'rag-priority-analysis'}
        ).json()
        == original
    )
    assert provider.calls == 1
    # An analyst can confirm different levels later without resubmitting optional text.
    updated = c.post(
        url + '/context',
        json={'impact': 'low', 'urgency': 'medium'},
        headers={'Idempotency-Key': 'confirm-priority'},
    ).json()
    assert updated['business_context'] == ticket['business_context']
    assert (
        c.post(
            url + '/context',
            json={
                'impact': 'low',
                'urgency': 'medium',
                'business_context': '',
            },
            headers={'Idempotency-Key': 'confirm-priority'},
        ).status_code
        == 409
    )
    new = c.post(
        url + '/analyses', json={}, headers={'Idempotency-Key': 'confirmed-priority-analysis'}
    ).json()
    assert new['classification']['priority'] == 'P4'
    assert new['classification']['priority_assessment']['status'] == 'confirmed_context'
    audit = c.get(f'/api/v1/analyses/{original["id"]}/audit').json()
    assert audit['analysis']['classification']['priority'] == 'P1'
    assert 'analyst@example.com' not in str(audit)


def test_provider_failure_leaves_priority_unknown_and_requests_facts():
    class Unavailable:
        def classify(self, *args):
            raise TimeoutError()

    c, _ = client(Unavailable())
    ticket = c.post(
        '/api/v1/tickets',
        json={
            'title': 'VPN issue',
            'description': 'VPN connection fails',
            'business_context': FACTS,
        },
        headers={'Idempotency-Key': 'unavailable-intake'},
    ).json()
    analysis = c.post(
        f'/api/v1/tickets/{ticket["id"]}/analyses',
        json={},
        headers={'Idempotency-Key': 'unavailable-analysis'},
    ).json()
    assert analysis['classification']['priority'] is None
    assert analysis['classification']['priority_assessment']['requires_review'] is True



@pytest.mark.parametrize('urgency_fact', [
    'Three colleagues on the team report this.',
    'Sign-in goes in circles in the normal browser.',
    'Timing and workarounds have not been reported.',
])
def test_a_symptom_or_unknown_timing_cannot_evidence_urgency(urgency_fact):
    impact_fact = 'Only my account is affected.'
    result = assess_priority(
        {'description': urgency_fact, 'business_context': impact_fact},
        {
            'impact': {'level': 'low', 'ticket_excerpt': impact_fact},
            'urgency': {'level': 'high', 'ticket_excerpt': urgency_fact},
        },
    )
    assert result['impact'] == 'low'
    assert result['urgency'] is None
    assert result['priority'] is None


@pytest.mark.parametrize(('workaround', 'extra', 'citation', 'expected'), [
    ('Temporary runners let us work at half speed until tomorrow.', '', 'workaround', 'P2'),
    ('We can continue processing cases using a temporary queue until tomorrow.', '', 'workaround', 'P2'),
    ('Temporary runners let us work at half speed until tomorrow.',
     'The critical release deadline is in five minutes.', 'extra', 'P1'),
    ('Temporary runners let us work at half speed until tomorrow.',
     'The critical release deadline is in five minutes.', 'workaround', None),
    ('', 'There is no workaround and work must resume immediately.', 'extra', 'P1'),
])
def test_high_urgency_citation_accounts_for_workaround_and_deadline(workaround, extra, citation, expected):
    impact = 'All engineering groups across the entire organization are affected.'
    excerpt = {'workaround': workaround, 'extra': extra}[citation]
    result = assess_priority(
        {'description': 'Every build is stuck waiting.', 'business_context': ' '.join((impact, workaround, extra))},
        {
            'impact': {'level': 'high', 'ticket_excerpt': impact},
            'urgency': {'level': 'high', 'ticket_excerpt': excerpt},
        },
    )
    assert result['priority'] == expected
    assert bool(result['missing_information']) == (expected is None)


@pytest.mark.parametrize(('context', 'urgency', 'expected', 'excerpt'), [
    ('Temporary runners let us work at half speed until tomorrow.', None, 'P2',
     'Temporary runners let us work at half speed until tomorrow.'),
    ('Temporary runners let us work at half speed until tomorrow.',
     {'level': 'high', 'ticket_excerpt': 'Every build is stuck waiting.'}, 'P2',
     'Temporary runners let us work at half speed until tomorrow.'),
    ('There is no workaround and the release deadline is in five minutes.',
     {'level': 'high', 'ticket_excerpt': 'There is no workaround and the release deadline is in five minutes.'}, 'P1',
     'There is no workaround and the release deadline is in five minutes.'),
    ('Temporary runners let us work at half speed until tomorrow. That workaround failed.', None, None, None),
    ('Temporary runners might let us work at half speed until tomorrow.', None, None, None),
])
def test_build_priority_uses_current_workaround_when_model_urgency_is_missing(context, urgency, expected, excerpt):
    impact = 'All engineering groups across the entire organization are affected.'
    provider = Provider(
        category='Platform', subcategory='Build queue', scope='supported',
        ticket_excerpt='Every build is stuck waiting.',
        priority_signals={'impact': {'level': 'high', 'ticket_excerpt': impact}, 'urgency': urgency},
    )
    c, _ = client(provider)
    ticket = c.post(
        '/api/v1/tickets',
        json={
            'title': 'Build queue is stalled across the organization',
            'description': 'Every build is stuck waiting. The pool has no available workers.',
            'business_context': f'{impact} {context}',
        },
        headers={'Idempotency-Key': 'build-queue-intake'},
    ).json()
    analysis = c.post(
        f'/api/v1/tickets/{ticket["id"]}/analyses', json={},
        headers={'Idempotency-Key': 'build-queue-analysis'},
    ).json()
    assessment = analysis['classification']['priority_assessment']
    assert assessment['impact'] == 'high'
    assert assessment['priority'] == expected
    assert assessment['excerpts']['urgency'] == excerpt
    assert assessment['requires_review']
    if expected == 'P2':
        assert assessment['sources']['urgency'] == 'ticket_evidence'
