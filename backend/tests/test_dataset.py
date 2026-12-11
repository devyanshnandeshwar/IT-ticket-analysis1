import json
from datetime import datetime, timezone
from pathlib import Path

from backend.scripts.import_dataset import load_csv
from backend.ticket_api.storage import MemoryStore, demo_sources, eligible

ROOT=Path(__file__).parents[2]


def test_supplied_splits_are_disjoint_and_only_history_is_indexed():
    master=load_csv(ROOT/'data/supplied/tickets.csv')
    sources=demo_sources()
    indexed={r['id'] for r in sources if r['source_type']=='ticket'}
    assert len(indexed)==1000
    assert indexed=={r['ticket_id'] for r in master if r['dataset_split']=='Historical' and r['status']=='Resolved'}
    for filename in ['validation_inputs.csv','test_inputs.csv']:
        inputs=load_csv(ROOT/'data/supplied'/filename)
        assert not indexed & {r['ticket_id'] for r in inputs}
        assert not {'category','priority','root_cause_id','resolution_notes'} & set(inputs[0])
    assert not any({'root_cause_id','duplicate_group_id','case_type','diagnostic_answer'} & set(s) for s in sources)


def test_restricted_and_future_history_never_enter_search_results():
    store=MemoryStore()
    now=datetime(2026,1,7,tzinfo=timezone.utc)
    hits=store.search('private sites gateway VPN', {'application':'Corporate Workspace'}, now)
    assert hits
    for hit in hits:
        assert hit['visibility']=='demo'
        assert datetime.fromisoformat(hit['available_at'])<=now
    assert all(s['steps']==[] for s in demo_sources() if s['source_type']=='ticket')


def test_only_approved_current_articles_are_reviewed():
    for s in demo_sources():
        if s['source_type']=='kb':
            assert s['reviewed']==(s['approval_status']=='Approved' and not s['superseded_by'])
            assert s['applicable_versions']
            assert s['diagnostic_question']
