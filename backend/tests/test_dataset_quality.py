"""Quality gates for the balanced synthetic benchmark; not real-world validation."""
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations, product
from pathlib import Path
import hashlib
import json
import csv
import io
import re
from zipfile import ZipFile

import pytest

from backend.scripts.import_dataset import load_csv
from backend.ticket_api.analysis import priority

RAW = Path(__file__).parents[2] / 'data/supplied'


def test_each_split_retains_subcategory_and_priority_balance():
    rows = load_csv(RAW / 'tickets.csv')
    for split, per_label in [('Historical', 50), ('Validation', 5), ('Test', 10)]:
        group = [r for r in rows if r['dataset_split'] == split]
        assert len(group) == 20 * per_label
        assert len({r['subcategory'] for r in group}) == 20
        assert set(Counter(r['subcategory'] for r in group).values()) == {per_label}
        assert Counter(r['priority'] for r in group) == {p: 5 * per_label for p in ['P1','P2','P3','P4']}


def test_application_lookup_cannot_solve_classification():
    rows = load_csv(RAW / 'tickets.csv')
    counts = defaultdict(Counter)
    for row in rows:
        if row['dataset_split'] == 'Historical':
            counts[row['application']][row['subcategory']] += 1
    for split in ['Validation', 'Test']:
        heldout = [r for r in rows if r['dataset_split'] == split]
        correct = sum(counts[r['application']].most_common(1)[0][0] == r['subcategory'] for r in heldout)
        assert correct / len(heldout) <= .25


def test_priority_matrix_has_all_nine_combinations_in_each_split():
    rows = load_csv(RAW / 'tickets.csv')
    expected = set(product(['High', 'Medium', 'Low'], repeat=2))
    for split in ['Historical', 'Validation', 'Test']:
        group = [r for r in rows if r['dataset_split'] == split]
        assert {(r['business_impact'], r['urgency']) for r in group} == expected
    for row in rows:
        assert priority(row['business_impact'].lower(), row['urgency'].lower()) == row['priority']


def test_no_exact_intake_wording_is_shared_between_splits():
    rows = load_csv(RAW / 'tickets.csv')
    for field in ['title', 'description', 'symptoms']:
        groups = [{r[field].strip().casefold() for r in rows if r['dataset_split'] == split}
                  for split in ['Historical', 'Validation', 'Test']]
        for left, right in combinations(groups, 2):
            assert not left & right, field


def test_every_subcategory_has_a_test_only_cause_without_kb_answers():
    rows = load_csv(RAW / 'tickets.csv')
    keys = load_csv(RAW / 'evaluation_key.csv')
    ids = {r['ticket_id'] for r in keys if r['case_type'] == 'unseen cause'}
    unseen = [r for r in rows if r['ticket_id'] in ids]
    assert len(unseen) == 20
    assert len({r['subcategory'] for r in unseen}) == 20
    known = {r['root_cause_id'] for r in rows if r['dataset_split'] != 'Test'}
    kb_causes = {r['root_cause_id'] for r in load_csv(RAW / 'kb_articles.csv')}
    assert not {r['root_cause_id'] for r in unseen} & (known | kb_causes)
    assert all(not r['kb_article_id'] and not r['duplicate_group_id'] for r in unseen)


def test_references_duplicate_identity_intake_views_and_time_are_consistent():
    rows = load_csv(RAW / 'tickets.csv')
    master = {r['ticket_id']: r for r in rows}
    assert len(master) == len(rows)
    articles = {r['kb_id']: r for r in load_csv(RAW / 'kb_articles.csv')}
    groups = defaultdict(list)
    for row in rows:
        if row['kb_article_id']:
            article = articles[row['kb_article_id']]
            assert article['application'] == row['application']
            assert article['root_cause_id'] == row['root_cause_id']
        if row['duplicate_group_id']:
            groups[row['duplicate_group_id']].append(row)
        for field in ['first_response_at','recommended_at','resolved_at']:
            if row[field]:
                assert datetime.fromisoformat(row[field]) >= datetime.fromisoformat(row['created_at'])
    for group in groups.values():
        assert len({(r['application'], r['environment'], r['root_cause_id']) for r in group}) == 1
    for split in ['validation', 'test']:
        inputs = load_csv(RAW / f'{split}_inputs.csv')
        assert {r['ticket_id'] for r in inputs} == {r['ticket_id'] for r in rows if r['dataset_split'].lower() == split}
        assert not {'category','subcategory','priority','root_cause_id','resolution_notes'} & set(inputs[0])
        assert all(all(master[r['ticket_id']][k] == v for k,v in r.items()) for r in inputs)


def test_manifest_hashes_and_runtime_match_current_csvs():
    from backend.scripts.import_dataset import convert
    from backend.ticket_api.storage import demo_sources
    manifest = json.loads((RAW / 'manifest.json').read_text())
    assert manifest['synthetic'] is True
    for name, expected in manifest['files_sha256'].items():
        assert hashlib.sha256((RAW / name).read_bytes()).hexdigest() == expected
    assert demo_sources() == convert(load_csv(RAW / 'tickets.csv'), load_csv(RAW / 'kb_articles.csv'))
    assert all(r['version'] == 'synthetic-v2' for r in demo_sources() if r['source_type'] == 'ticket')
    metadata = json.loads((RAW / 'provenance.json').read_text())
    assert {r['ticket_id'] for r in metadata} == {r['ticket_id'] for r in load_csv(RAW / 'tickets.csv')}
    assert all(r['synthetic'] and r['review_status'] == 'agent_authored_not_independently_reviewed' for r in metadata)


def test_rebuild_is_reproducible_and_keeps_observed_feedback(tmp_path):
    from backend.scripts.build_dataset_v2 import build
    _, manifest = build(tmp_path)
    for name in manifest['files_sha256']:
        assert (tmp_path / name).read_bytes() == (RAW / name).read_bytes()
    assert json.loads((tmp_path / 'manifest.json').read_text()) == json.loads((RAW / 'manifest.json').read_text())
    feedback = tmp_path / 'feedback.csv'
    feedback.write_text('run_id,match_ticket_id,verdict,reviewer,timestamp\nr1,t1,useful,analyst,2026-12-11\n')
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    with pytest.raises(ValueError, match='Refusing to overwrite observed rows'):
        build(tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_failed_attempt_challenges_preserve_the_action_that_was_tried():
    with ZipFile(RAW.parent / 'archive/synthetic-v1.zip') as archive:
        originals = {r['ticket_id']: r for r in csv.DictReader(io.StringIO(archive.read('tickets.csv').decode()))}
    current = {r['ticket_id']: r for r in load_csv(RAW / 'tickets.csv')}
    for case in load_csv(RAW / 'evaluation_key.csv'):
        if case['case_type'] == 'failed prior attempt':
            original = originals[case['ticket_id']]['description']
            action = re.search(r'try this step: (.*?)\. I tried it', original).group(1)
            assert action in current[case['ticket_id']]['description']


def test_evaluation_fingerprint_changes_when_dataset_manifest_changes(tmp_path, monkeypatch):
    from backend.scripts import evaluate
    (tmp_path / 'backend').symlink_to(RAW.parents[1] / 'backend', target_is_directory=True)
    target = tmp_path / 'data/supplied'
    target.mkdir(parents=True)
    manifest = target / 'manifest.json'
    manifest.write_bytes((RAW / 'manifest.json').read_bytes())
    monkeypatch.setattr(evaluate, 'ROOT', tmp_path)
    before = evaluate.policy_hash()
    changed = json.loads(manifest.read_text())
    changed['files_sha256']['test_inputs.csv'] = 'different-input-snapshot'
    manifest.write_text(json.dumps(changed))
    assert evaluate.policy_hash() != before
