"""Leakage and serving contracts for the offline retraining workflow."""
import json
from datetime import datetime, timezone

import pytest


def test_grouping_is_transitive_and_blank_ids_do_not_join_rows():
    from backend.scripts.audit_splits import group_rows
    rows = [dict(ticket_id='a', title='one', symptoms='alpha', duplicate_group_id='d'),
            dict(ticket_id='b', title='two', symptoms='beta', duplicate_group_id='d'),
            dict(ticket_id='c', title='two', symptoms='gamma'),
            dict(ticket_id='z', title='other', symptoms='delta')]
    groups = group_rows(rows)
    assert groups['a'] == groups['b'] == groups['c']
    assert groups['a'] != groups['z']
    assert groups == group_rows(list(reversed(rows)))


def test_audit_preserves_exposed_test_and_does_not_claim_feasible_quotas():
    from backend.scripts.audit_splits import audit
    report = audit()
    assert report['raw_counts'] == {'Historical': 1000, 'Validation': 100, 'Test': 200}
    assert report['target_feasible'] is False
    assert len(report['suites']['exposed_regression']['ids']) == 200
    training = set(report['suites']['training']['ids'])
    assert not training.intersection(report['suites']['exposed_regression']['ids'])
    groups = {r['id']: r['group'] for r in report['records']}
    train_groups = {groups[i] for i in training}
    for name in ('independent_validation', 'independent_test'):
        assert not train_groups.intersection(groups[i] for i in report['suites'][name]['ids'])
    assert report['missing_training_labels'] == ['Payroll']
    assert report['grouped_cv_feasible'] is False
    assert report['suites']['independent_test']['benchmark_status'] == 'exposed synthetic regression subset'


def test_intake_preparation_preserves_negation_codes_and_ignores_outcomes():
    from backend.ticket_api.features import intake_text
    row = dict(title='Not a VPN fault', description='DNS-404 is not confirmed.',
               category='LEAK', resolution_notes='LEAK', symptoms='LEAK', assignment_group='LEAK', application='LEAK')
    text = intake_text(row)
    assert text == 'Not a VPN fault DNS-404 is not confirmed.'
    assert 'LEAK' not in text


def test_training_fold_keeps_authored_variants_together():
    from backend.scripts.train_classifier import grouped_folds
    rows = [dict(ticket_id=f'{label}{i}', subcategory=label) for label in ['x', 'y'] for i in range(4)]
    groups = {r['ticket_id']: r['subcategory'] + str(int(r['ticket_id'][-1]) // 2) for r in rows}
    folds = grouped_folds(rows, groups, n_splits=2)
    for train, heldout in folds:
        assert {groups[rows[i]['ticket_id']] for i in train}.isdisjoint(groups[rows[i]['ticket_id']] for i in heldout)
        assert {rows[i]['subcategory'] for i in train} == {'x', 'y'}
    with pytest.raises(ValueError, match='independent groups'):
        grouped_folds(rows, {r['ticket_id']:r['subcategory'] for r in rows}, n_splits=2)


def test_threshold_does_not_lower_reliability_for_coverage():
    from backend.scripts.train_classifier import acceptance_policy
    assert acceptance_policy([.99]*10, [True]*10)['threshold'] is None
    assert acceptance_policy([.99]*50, [i % 2 == 0 for i in range(50)])['threshold'] is None
    good = acceptance_policy([.95]*50, [True]*50)
    assert good['threshold'] == .95
    assert good['precision_interval'][0] >= .90


def test_frozen_baseline_temporal_gate_and_integrity(tmp_path):
    from backend.ticket_api.frozen_classifier import FrozenClassifier
    from backend.ticket_api.baseline import TextBaseline
    from backend.ticket_api.features import FEATURE_VERSION
    from backend.ticket_api.classification import load_taxonomy
    model = TextBaseline().fit([dict(title='VPN', description='gateway', category='Network', subcategory='VPN')])
    bundle = dict(version='classifier-artifact-v1', feature_version=FEATURE_VERSION, model=model.export(),
                  model_name='baseline', training_available_at='2026-06-01T00:00:00+00:00', training_rows=1,
                  taxonomy=load_taxonomy(), acceptance_policy={'threshold':None})
    path = tmp_path/'model.json'
    path.write_text(json.dumps(bundle))
    frozen = FrozenClassifier(path)
    assert frozen.predict({'description':'VPN gateway'}, datetime(2026, 1, 1, tzinfo=timezone.utc))['scores'] == []
    snapshot = frozen.predict({'description':'VPN gateway'}, datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert snapshot['scores'][0]['subcategory']=='VPN'
    assert snapshot['frozen'] and not snapshot['automatic_accepted']
    bundle['feature_version']='wrong'
    path.write_text(json.dumps(bundle))
    with pytest.raises(ValueError, match='feature'):
        FrozenClassifier(path)


def test_requests_never_fit_models(monkeypatch):
    from backend.scripts.historical_classifier import HybridClassifier
    from backend.ticket_api.storage import MemoryStore
    from backend.ticket_api.baseline import TextBaseline
    from backend.tests.test_evidence import source
    engine = HybridClassifier(MemoryStore(sources=[source(source_type='ticket')]), policy={})
    def no_fit(*args, **kwargs):
        raise AssertionError('fit called during request')
    monkeypatch.setattr(TextBaseline, 'fit', no_fit)
    result = engine.classify({'description':'VPN error 809'}, [], datetime(2026,12,10,tzinfo=timezone.utc))
    assert result['category']=='Network'


def test_calibration_pipeline_handles_disjoint_training_groups():
    from backend.scripts.train_classifier import fit_candidate
    from backend.ticket_api.features import intake_text
    rows=[]
    groups={}
    for category,word in [('VPN','gateway'),('Printing','spooler')]:
        for i in range(6):
            row=dict(ticket_id=f'{category}-{i}',title=f'{word} unavailable',description=f'{word} not ready {i}',subcategory=category)
            rows.append(row)
            groups[row['ticket_id']]=row['ticket_id']
    for kind in ('logistic','svm'):
        model=fit_candidate(kind,rows,groups)
        probabilities=model.predict_proba(['gateway not ready'])
        assert probabilities.sum()==pytest.approx(1)
        assert model.predict(['gateway not ready'])[0]=='VPN'


def test_candidate_artifact_checksum_checked_before_loading(tmp_path):
    from backend.ticket_api.frozen_classifier import FrozenClassifier
    path=tmp_path/'untrusted.joblib'
    path.write_bytes(b'not a model')
    path.with_suffix('.sha256').write_text('incorrect')
    with pytest.raises(ValueError,match='checksum'):
        FrozenClassifier(path)


def test_model_abstains_after_corpus_activation_changes():
    from backend.scripts.historical_classifier import HybridClassifier
    from backend.ticket_api.storage import MemoryStore
    store=MemoryStore()
    engine=HybridClassifier(store)
    assert engine.local({'description':'VPN gateway'},datetime(2026,12,10,tzinfo=timezone.utc))['scores']
    store.corpus_version='new-corpus-with-revoked-training-access'
    snapshot=engine.local({'description':'VPN gateway'},datetime(2026,12,10,tzinfo=timezone.utc))
    assert snapshot['scores']==[]
    assert not snapshot['automatic_accepted']
    assert snapshot['unavailable_reason']=='classifier_corpus_mismatch'
