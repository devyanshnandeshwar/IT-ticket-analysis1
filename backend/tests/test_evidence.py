from backend.tests.intake_fixture import Provider as IntakeProvider
from datetime import datetime, timezone

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


def source(**changes):
    return dict(id='KB-VPN', source_type='kb', version='1', title='VPN error 809',
                text='VPN cannot connect with error 809', category='Network', subcategory='VPN',
                application='VPN', environment='prod', status='resolved', assignment_group='Network',
                available_at='2026-01-01T00:00:00+00:00', created_at='2026-01-01T00:00:00+00:00',
                visibility='demo', reviewed=True, steps=['Check the approved VPN service status.'],
                verification='Verify a synthetic connection succeeds.', synthetic=True) | changes


def test_unreviewed_private_future_and_wrong_environment_are_not_resolution_sources():
    from backend.ticket_api.analysis import Analyzer
    from backend.ticket_api.storage import MemoryStore
    for change in [{'reviewed': False}, {'visibility': 'private'}, {'available_at': '2027-01-01T00:00:00+00:00'}, {'environment': 'dev'}]:
        a = Analyzer(MemoryStore(sources=[source(**change)]), IntakeProvider())
        r = a.analyze({'id':'x', 'description':'VPN error 809', 'application':'VPN','environment':'prod'}, {}, NOW)
        assert r['resolution_paths'] == []
        if change.get('visibility') == 'private' or 'available_at' in change:
            assert r['kb_matches'] == []


def test_insufficient_model_evidence_suppresses_paths_even_when_confident():
    from backend.ticket_api.analysis import Analyzer
    from backend.ticket_api.storage import MemoryStore
    class Provider(IntakeProvider):
        def generate(self, *args):
            return {'category':'Network','subcategory':'VPN','confidence':0.99,'insufficient_evidence':True,
                    'recommendations':[{'source_id':'KB-VPN','step_indexes':[0]}]}, 'test', 'fake'
    r = Analyzer(MemoryStore(sources=[source()]), Provider()).analyze(
        {'id':'x','description':'VPN error 809','application':'VPN','environment':'prod'}, {}, NOW)
    assert not r['resolution_paths']
    assert r['disposition'] in ['clarify','escalate']


def test_model_cannot_introduce_actions_and_every_step_has_exact_source():
    from backend.ticket_api.analysis import Analyzer
    from backend.ticket_api.storage import MemoryStore
    class Provider(IntakeProvider):
        def generate(self, *args):
            return {'category':'Network','subcategory':'VPN','confidence':0.9,
                    'recommendations':[{'source_id':'KB-VPN','step_indexes':[0], 'steps':['Delete production data']}]}, 'test', 'fake'
    r = Analyzer(MemoryStore(sources=[source()]), Provider()).analyze(
        {'id':'x','description':'VPN error 809','application':'VPN','environment':'prod','impact':'low','urgency':'low'}, {}, NOW)
    assert 'Delete production data' not in str(r)
    for path in r['resolution_paths']:
        for step in path['steps']:
            assert step['text'] == step['evidence'][0]['excerpt']
            assert step['evidence'][0]['source_version'] == '1'


def test_no_keyword_overlap_does_not_return_unrelated_fix():
    from backend.ticket_api.analysis import Analyzer
    from backend.ticket_api.storage import MemoryStore
    r = Analyzer(MemoryStore(sources=[source()])).analyze({'id':'x','description':'coffee machine leaking water'}, {}, NOW)
    assert r['resolution_paths'] == []
    assert r['classification']['category'] == 'unknown'


def test_priority_missing_inputs_and_complete_matrix():
    from backend.ticket_api.analysis import priority
    assert priority(None, 'high') is None
    for impact, expected in [('high',['P1','P2','P3']),('medium',['P2','P3','P4']),('low',['P3','P4','P4'])]:
        assert [priority(impact,u) for u in ['high','medium','low']] == expected


def test_duplicate_is_only_candidate_and_all_filters_apply():
    from backend.ticket_api.storage import MemoryStore
    store = MemoryStore(sources=[source(id='T-1', source_type='ticket'), source(id='KB-2', environment='dev')])
    hits = store.search('VPN error 809', {'environment':'prod'}, NOW)
    assert [h['id'] for h in hits] == ['T-1']
    assert hits[0]['relation'] != 'confirmed_duplicate'


def test_provider_failure_is_visible_and_low_confidence_cannot_recommend():
    from backend.ticket_api.analysis import Analyzer
    from backend.ticket_api.storage import MemoryStore
    class Broken(IntakeProvider):
        def generate(self, *args):
            raise TimeoutError('unavailable')
    ticket = {'description':'VPN error 809', 'application':'VPN', 'environment':'prod'}
    result = Analyzer(MemoryStore(sources=[source()]), Broken()).analyze(ticket, {}, NOW)
    assert result['degraded'] and result['resolution_paths']
    class Uncertain(IntakeProvider):
        def generate(self, *args):
            return {'confidence':0.1,'recommendations':[{'source_id':'KB-VPN','step_indexes':[0]}]}, 'test','fake'
    assert not Analyzer(MemoryStore(sources=[source()]), Uncertain()).analyze(ticket, {}, NOW)['resolution_paths']


def test_missing_environment_requests_clarification_without_paths():
    from backend.ticket_api.analysis import Analyzer
    from backend.ticket_api.storage import MemoryStore
    result = Analyzer(MemoryStore(sources=[source()]), IntakeProvider()).analyze({'description':'VPN error 809','application':'VPN'}, {}, NOW)
    assert not result['resolution_paths']
    assert 'Which environment is affected?' in result['questions']


def test_dataset_article_requires_exact_version_and_diagnostic_confirmation():
    from backend.ticket_api.analysis import Analyzer
    from backend.ticket_api.storage import MemoryStore
    article = source(applicable_versions=['5.2'], diagnostic_question='Is the old gateway configured?', diagnostic_clue='old gateway is configured')
    analyzer = Analyzer(MemoryStore(sources=[article]), IntakeProvider())
    ticket = {'description':'VPN error 809','application':'VPN','environment':'prod','application_version':'5.1'}
    assert not analyzer.analyze(ticket,{},NOW)['resolution_paths']
    ticket['application_version']='5.2'
    assert not analyzer.analyze(ticket,{},NOW)['resolution_paths']
    ticket['diagnostic_answers']={'KB-VPN':'yes'}
    assert analyzer.analyze(ticket,{},NOW)['resolution_paths']
    ticket['diagnostic_answers']={'KB-VPN':'no'}
    assert not analyzer.analyze(ticket,{},NOW)['resolution_paths']


def test_analysis_never_uses_history_resolved_after_intake():
    from backend.ticket_api.analysis import Analyzer
    from backend.ticket_api.storage import MemoryStore
    analyzer = Analyzer(MemoryStore(sources=[source(available_at='2026-12-01T00:00:00+00:00')]), IntakeProvider())
    result=analyzer.analyze({'description':'VPN error 809','application':'VPN','environment':'prod','created_at':'2026-01-01T00:00:00+00:00'}, {}, NOW)
    assert not result['kb_matches']


def test_shared_error_code_is_only_an_unconfirmed_duplicate_candidate():
    from backend.ticket_api.storage import MemoryStore
    store=MemoryStore(sources=[source(source_type='ticket',text='VPN-201 connection failed')])
    hit=store.search('VPN-201 connection failed',{},NOW)[0]
    assert hit['relation']=='possible_duplicate'
    assert 'must be confirmed' in hit['duplicate_basis']
