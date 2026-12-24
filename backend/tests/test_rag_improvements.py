from backend.tests.intake_fixture import Provider as IntakeProvider
from datetime import datetime, timezone

import pytest

from backend.tests.test_evidence import source
from backend.ticket_api.analysis import Analyzer
from backend.ticket_api.storage import MemoryStore

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


def test_approval_and_known_version_constraints_apply_before_top_five():
    stale = [source(id=f'bad-{i}', title='VPN VPN gateway unavailable', approval_status='Draft') for i in range(8)]
    wrong = [source(id=f'wrong-{i}', applicable_versions=['old']) for i in range(8)]
    good = source(id='good', title='gateway symptom', applicable_versions=['5.2'], approval_status='Approved')
    hits = MemoryStore(sources=stale + wrong + [good]).search('VPN gateway', {'application_version':'5.2'}, NOW)
    assert [h['id'] for h in hits] == ['good']


def test_semantic_match_with_confirmed_diagnostic_can_support_paraphrase_without_overlap():
    class SemanticStore(MemoryStore):
        def search(self, query, filters, now, embedding=None):
            return [source(title='VPN gateway', text='remote tunnel profile', score=.02,
                           semantic_match=True, diagnostic_question='Is the prior endpoint selected?', diagnostic_clue='prior endpoint selected')]
    ticket = {'description':'Staff pages time out', 'application':'VPN', 'environment':'prod',
              'diagnostic_answers':{'KB-VPN':'yes'}}
    result = Analyzer(SemanticStore(sources=[]), IntakeProvider()).analyze(ticket, {}, NOW)
    assert result['resolution_paths']
    ticket['diagnostic_answers']={'KB-VPN':'no'}
    assert not Analyzer(SemanticStore(sources=[]), IntakeProvider()).analyze(ticket, {}, NOW)['resolution_paths']


def test_semantic_match_alone_does_not_approve_unvalidated_procedure():
    class SemanticStore(MemoryStore):
        def search(self, *args, **kwargs):
            return [source(title='VPN', text='remote tunnel', score=.02, semantic_match=True)]
    result = Analyzer(SemanticStore(sources=[]), IntakeProvider()).analyze(
        {'description':'coffee leaking', 'application':'VPN','environment':'prod'}, {}, NOW)
    assert not result['resolution_paths']


def test_failed_resolution_never_becomes_a_fix_even_if_reviewed():
    failed = source(source_type='ticket', resolution_success=False)
    result = Analyzer(MemoryStore(sources=[failed]), IntakeProvider()).analyze(
        {'description':'VPN error 809', 'application':'VPN','environment':'prod'}, {}, NOW)
    assert not result['resolution_paths']
    assert result['warnings']


def test_memory_corpus_is_snapshot_and_digest_changes_with_content():
    sources = [source()]
    store = MemoryStore(sources=sources)
    version = store.corpus_version
    sources[0]['title']='mutated after activation'
    assert store.search('VPN', {}, NOW)[0]['title'] == 'VPN error 809'
    assert MemoryStore(sources=sources).corpus_version != version


def test_embedding_contract_rejects_wrong_dimension():
    with pytest.raises(ValueError, match='1536'):
        MemoryStore(sources=[source()]).search('VPN', {}, NOW, embedding=[1,0])


def test_already_failed_action_is_not_recommended_again():
    article = source(steps=['Confirm the gateway.', 'Import the approved gateway profile.', 'Verify access.'])
    result = Analyzer(MemoryStore(sources=[article]), IntakeProvider()).analyze(
        {'description':'VPN error 809. Already attempted without resolving the symptom: Import the approved gateway profile. Please reassess before repeating it.',
         'application':'VPN','environment':'prod'}, {}, NOW)
    assert not result['resolution_paths']
    assert any('failed' in q.lower() or 'attempt' in q.lower() for q in result['questions'])


@pytest.mark.parametrize('description', [
    'I cannot confirm prior endpoint selected',
    'Prior endpoint selected is false',
    'Prior endpoint selected is not confirmed',
    'Is prior endpoint selected?'])
def test_uncertain_or_denied_clue_never_authorizes_semantic_procedure(description):
    class SemanticStore(MemoryStore):
        def search(self,*args,**kwargs):
            return [source(title='VPN gateway',text='remote profile',score=.02,semantic_match=True,
                           diagnostic_question='Is the prior endpoint selected?',diagnostic_clue='prior endpoint selected')]
    result=Analyzer(SemanticStore(sources=[]), IntakeProvider()).analyze(
        {'description':description,'application':'VPN','environment':'prod'}, {},NOW)
    assert not result['resolution_paths']
    assert bool(result['diagnostics']) == ('is false' not in description)


def test_lexical_tuned_policy_does_not_implicitly_enable_fused_mode(monkeypatch):
    from backend.ticket_api import retrieval as storage
    vector=[1.0]+[0.0]*1535
    store=MemoryStore(sources=[source(embedding=vector,embedding_model=storage.EMBEDDING_MODEL)])
    monkeypatch.setattr(storage,'retrieval_policy',lambda:{'corpus_version':store.corpus_version,'mode':'lexical','candidate_limit':5})
    assert store.search('unknownword',{},NOW,embedding=vector)==[]
    assert store.search('unknownword',{'_retrieval_mode':'dense','_candidate_limit':20},NOW,embedding=vector)
