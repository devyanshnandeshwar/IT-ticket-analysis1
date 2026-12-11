"""Public behavior that must survive the classifier/retrieval refactor."""

import sys

import pytest

from backend.scripts.train_classifier import metrics
from backend.ticket_api.baseline import TextBaseline
from backend.ticket_api.storage import retrieval_settings


@pytest.mark.parametrize(
    ('filters', 'corpus', 'override', 'expected'),
    [
        ({}, 'active', '', ('lexical', 5)),
        ({'_retrieval_mode': 'dense'}, 'active', '', ('dense', 20)),
        ({}, 'active', 'fused', ('fused', 20)),
        ({}, 'different', '', ('fused', 20)),
        ({'_candidate_limit': 500}, 'active', '', ('lexical', 100)),
        ({'_candidate_limit': 1}, 'active', '', ('lexical', 5)),
        ({'_retrieval_mode': 'lexical'}, 'active', 'dense', ('lexical', 5)),
    ],
)
def test_retrieval_configuration_precedence_and_candidate_bounds(
    monkeypatch, filters, corpus, override, expected
):
    owner = sys.modules[retrieval_settings.__module__]
    monkeypatch.setattr(
        owner,
        'retrieval_policy',
        lambda: {
            'corpus_version': 'active',
            'mode': 'lexical',
            'candidate_limit': 5,
        },
    )
    monkeypatch.setenv('RAG_RETRIEVAL_MODE', override)
    assert retrieval_settings(filters, corpus, embedding=[1.0]) == expected


def test_confidence_metrics_preserve_unknowns_and_acceptance_denominators():
    model = TextBaseline().fit(
        [
            dict(title='tunnel', description='gateway', category='Network', subcategory='VPN'),
            dict(
                title='printer', description='spooler', category='Endpoint', subcategory='Printing'
            ),
        ]
    )
    rows = [
        dict(ticket_id='known', title='tunnel', description='', subcategory='VPN'),
        dict(ticket_id='unknown', title='coffee', description='', subcategory='Printing'),
    ]
    result = metrics(model, rows, ['Printing', 'VPN'], threshold=0.5)
    assert result['macro_f1'] == 0.5
    assert result['acceptance']['count'] == 1
    assert result['acceptance']['coverage'] == 0.5
    assert result['acceptance']['precision'] == 1
    assert result['predictions'][0]['confidence'] == pytest.approx(2 / 3)
    assert result['predictions'][1]['predicted'] == 'unknown'
    assert result['predictions'][1]['confidence'] == 0
    assert sum(bucket['count'] for bucket in result['reliability_bins']) == 2


def test_empty_confidence_cohort_has_no_invented_accuracy_or_precision():
    result = metrics(TextBaseline().fit([]), [], ['VPN'])
    assert result['macro_f1'] is None
    assert result['ece'] is None
    assert result['acceptance'] == {
        'count': 0,
        'coverage': 0,
        'precision': None,
        'precision_interval': None,
    }
