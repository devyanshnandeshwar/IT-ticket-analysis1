from datetime import datetime, timezone

import pytest

from backend.ticket_api.baseline import TextBaseline
from backend.ticket_api.storage import MemoryStore
from backend.tests.test_evidence import source

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


def test_probabilities_are_normalized_and_unknown_input_abstains():
    model = TextBaseline().fit([
        dict(title='VPN gateway', description='network connection profile', category='Network', subcategory='VPN'),
        dict(title='Printer queue', description='printing queue spooler', category='Endpoint', subcategory='Printing')])
    scores = model.predict_scores('VPN gateway profile')
    assert scores[0]['subcategory'] == 'VPN'
    assert sum(r['probability'] for r in scores) == pytest.approx(1)
    assert model.predict_scores('coffee beans') == []


def history():
    return [source(id=f'T-{i}', source_type='ticket', title='VPN gateway connection',
                   text='VPN gateway profile connection', reviewed=False) for i in range(4)]


def classifier(sources=None, policy=None):
    from backend.ticket_api.classification import HybridClassifier
    return HybridClassifier(MemoryStore(sources=history() if sources is None else sources), policy=policy or {})


class Provider:
    def __init__(self, **changes):
        self.calls = 0
        self.changes = changes

    def classify(self, ticket, evidence, taxonomy, reserve, release=None):
        self.calls += 1
        return dict(category='Network', subcategory='VPN', confidence=0.99,
                    evidence_ids=[], ticket_excerpt='VPN', needs_clarification=False,
                    missing_information=[], explanation='Ticket explicitly concerns VPN access.',
                    model='fake', usage={'input_tokens': 10, 'output_tokens': 5}) | self.changes


def test_classification_calls_provider_without_resolution_sources_and_labels_confidence():
    engine = classifier(sources=[])
    provider = Provider()
    result = engine.classify({'description': 'VPN access fails'}, [], NOW, provider)
    assert provider.calls == 1
    assert result['category'] == 'Network'
    assert result['route'] == 'openai'
    assert result['confidence_kind'] == 'uncalibrated model self-report'
    assert result['requires_review'] is True


def test_invalid_taxonomy_or_fabricated_evidence_is_rejected():
    engine = classifier(sources=[])
    for change in ({'category': 'Network', 'subcategory': 'Printing'},
                   {'evidence_ids': ['invented']}, {'ticket_excerpt': 'not in ticket'},
                   {'confidence': float('nan')}):
        result = engine.classify({'description': 'VPN access fails'}, [], NOW, Provider(**change))
        assert result['category'] == 'unknown'
        assert result['requires_review']
        assert result['routing_reason'] == 'provider_invalid_response'


def test_uncalibrated_local_result_requires_review_and_does_not_invent_confidence():
    engine = classifier()
    result = engine.classify({'description': 'VPN gateway profile'}, [], NOW)
    assert result['category'] == 'Network'
    assert result['requires_review']
    assert result['confidence_kind'] == 'uncalibrated local probability'
    assert 0 <= result['confidence'] <= 1


def test_calibrated_supported_local_result_skips_provider_but_conflict_does_not():
    engine = classifier()
    snapshot = engine.local({'description': 'VPN gateway profile'}, NOW)
    engine.policy = dict(training_sha256=snapshot['training_sha256'],
                         taxonomy_sha256=engine.taxonomy_sha256,
                         calibration_available_at='2026-06-01T00:00:00+00:00',
                         threshold=0, bins=[{'lower': 0, 'upper': 1.01, 'count': 50, 'correct': 50}])
    provider = Provider()
    hits = [source(id='T-1', source_type='ticket', score=1)]
    ticket = {'description': 'VPN gateway profile', 'impact': 'low', 'urgency': 'low'}
    result = engine.classify(ticket, hits, NOW, provider)
    assert result['route'] == 'local'
    assert result['requires_review'] is False
    assert result['confidence_kind'] == 'validation-bin estimate (synthetic)'
    assert provider.calls == 0
    hits[0].update(category='Endpoint', subcategory='Printing')
    assert engine.classify(ticket, hits, NOW, provider)['route'] == 'openai'
    assert provider.calls == 1
    hits[0].update(category='Network', subcategory='VPN')
    # Even an accepted category still needs the model when severity facts are not confirmed.
    result = engine.classify({'description': 'VPN gateway profile'}, hits, NOW, provider)
    assert provider.calls == 2
    assert result['requires_review'] is True


def test_future_training_and_calibration_are_not_available_to_earlier_ticket():
    engine = classifier([source(id='future', source_type='ticket', available_at='2027-01-01T00:00:00+00:00')])
    result = engine.classify({'description': 'VPN profile'}, [], NOW)
    assert result['category'] == 'unknown'
    engine = classifier()
    snapshot = engine.local({'description': 'VPN gateway profile'}, NOW)
    engine.policy = dict(training_sha256=snapshot['training_sha256'], taxonomy_sha256=engine.taxonomy_sha256,
                         calibration_available_at='2027-01-01T00:00:00+00:00', threshold=0,
                         bins=[{'lower': 0, 'upper': 1.01, 'count': 50, 'correct': 50}])
    result = engine.classify({'description': 'VPN gateway profile'}, [source(score=1)], NOW)
    assert result['requires_review']
    assert result['confidence_kind'] == 'uncalibrated local probability'


def test_provider_failure_preserves_local_suggestion_and_review():
    class Broken:
        def classify(self, *args):
            raise TimeoutError()
    result = classifier().classify({'description': 'VPN gateway profile'}, [], NOW, Broken())
    assert result['category'] == 'Network'
    assert result['requires_review']
    assert result['routing_reason'] == 'provider_unavailable'


def test_calibration_requires_enough_samples_and_rejects_unreliable_threshold():
    from backend.scripts.calibrate_classifier import fit_policy
    assert fit_policy([{'probability': .99, 'correct': True, 'supported': True}] * 10)['threshold'] is None
    bad = [{'probability': .99, 'correct': bool(i % 2), 'supported': True} for i in range(50)]
    assert fit_policy(bad)['threshold'] is None
    good = [{'probability': .95, 'correct': True, 'supported': True}] * 50
    assert fit_policy(good)['threshold'] == .95


def test_restricted_sources_never_train_classifier():
    engine = classifier([source(source_type='ticket', visibility='private')])
    assert engine.local({'description': 'VPN error 809'}, NOW)['training_rows'] == 0


def test_model_generation_cannot_overwrite_classification():
    from backend.ticket_api.analysis import Analyzer
    class ResolutionProvider:
        def generate(self, *args):
            return {'category': 'Endpoint', 'subcategory': 'Printing', 'confidence': .99,
                    'recommendations': [{'source_id': 'KB-VPN', 'step_indexes': [0]}]}, 'fake', 'fake'
    result = Analyzer(MemoryStore(sources=[source()]), ResolutionProvider()).analyze(
        {'description': 'VPN error 809', 'application': 'VPN', 'environment': 'prod'}, {}, NOW)
    assert result['classification']['category'] == 'Network'
    assert result['classification']['confidence'] is None
    assert result['resolution_paths']


def test_taxonomy_matches_supplied_labels_and_frozen_baseline_abstains_from_acceptance():
    import csv
    from pathlib import Path
    from backend.ticket_api.classification import HybridClassifier, load_taxonomy
    rows = list(csv.DictReader((Path(__file__).parents[2] / 'data/supplied/taxonomy.csv').open()))
    assert {(r['category'], r['subcategory']) for r in rows} == {
        (r['category'], r['subcategory']) for r in load_taxonomy()['labels']}
    engine = HybridClassifier(MemoryStore())
    snapshot = engine.local({'description': 'VPN gateway'}, NOW)
    assert snapshot['frozen'] is True
    assert snapshot['training_rows'] == 912
    assert len(snapshot['training_sha256']) == 64
    assert engine.calibrated(snapshot, NOW) is None
    assert snapshot['automatic_accepted'] is False
    # Legacy validation bins cannot calibrate a different frozen artifact.
    engine.policy = engine.policy | {'threshold': 0}
    assert engine.calibrated(snapshot, NOW) is None
