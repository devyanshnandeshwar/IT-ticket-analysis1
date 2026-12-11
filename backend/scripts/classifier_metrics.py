"""Classification scoring and confidence reports shared by offline experiments."""

from time import perf_counter

import numpy as np
from sklearn.metrics import classification_report, f1_score

from backend.scripts.calibrate_classifier import wilson_lower
from backend.ticket_api.baseline import TextBaseline
from backend.ticket_api.features import intake_text
from backend.ticket_api.privacy import clean


def precision_interval(correct, count):
    if not count:
        return None
    return [wilson_lower(correct, count), 1 - wilson_lower(count - correct, count)]


def acceptance_policy(probabilities, correct, min_samples=20, target=0.9):
    chosen, accepted = None, []
    for threshold in sorted(set(probabilities)):
        group = [bool(ok) for p, ok in zip(probabilities, correct) if p >= threshold]
        if len(group) >= min_samples and wilson_lower(sum(group), len(group)) >= target:
            chosen, accepted = float(threshold), group
            break
    count, successes = len(accepted), sum(accepted)
    # Wilson upper bound by complement; empty observations have no estimated precision.
    interval = precision_interval(successes, count)
    return {
        'threshold': chosen,
        'minimum_samples': min_samples,
        'target_precision_lower_bound': target,
        'selection_samples': len(correct),
        'accepted_samples': count,
        'accepted_errors': count - successes,
        'coverage': count / len(correct) if len(correct) else 0,
        'precision': successes / count if count else None,
        'precision_interval': interval,
    }


def model_predictions(model, rows):
    texts = [clean(intake_text(r)) for r in rows]
    if isinstance(model, TextBaseline):
        scored = [model.predict_scores(text) for text in texts]
        return [s[0]['subcategory'] if s else 'unknown' for s in scored], [
            s[0]['probability'] if s else 0 for s in scored
        ]
    predictions = list(model.predict(texts)) if texts else []
    # SVM margins must never be labelled probabilities when grouped calibration is unavailable.
    confidence = (
        list(model.predict_proba(texts).max(axis=1))
        if texts and hasattr(model, 'predict_proba')
        else None
    )
    return predictions, confidence


def metrics(model, rows, labels, threshold=None):
    started = perf_counter()
    predicted, probabilities = model_predictions(model, rows)
    elapsed = (perf_counter() - started) * 1000
    expected = [r['subcategory'] for r in rows]
    correctness = [a == b for a, b in zip(expected, predicted)]
    accepted = [
        i for i, p in enumerate(probabilities or []) if threshold is not None and p >= threshold
    ]
    good = sum(correctness[i] for i in accepted)
    bins = []
    for lower in (0, 0.2, 0.4, 0.6, 0.8):
        indexes = [
            i
            for i, p in enumerate(probabilities or [])
            if lower <= p < (1.000001 if lower == 0.8 else round(lower + 0.2, 1))
        ]
        if indexes:
            bins.append(
                {
                    'lower': lower,
                    'count': len(indexes),
                    'mean_confidence': float(np.mean([probabilities[i] for i in indexes])),
                    'accuracy': float(np.mean([correctness[i] for i in indexes])),
                }
            )
    return {
        'samples': len(rows),
        'evaluated_classes': sorted(set(expected)),
        'missing_evaluation_classes': sorted(set(labels) - set(expected)),
        'observed_label_macro_f1': float(
            f1_score(
                expected, predicted, labels=sorted(set(expected)), average='macro', zero_division=0
            )
        )
        if rows
        else None,
        'macro_f1': float(
            f1_score(expected, predicted, labels=labels, average='macro', zero_division=0)
        )
        if rows
        else None,
        'per_class': classification_report(
            expected, predicted, labels=labels, output_dict=True, zero_division=0
        )
        if rows
        else {},
        'acceptance': {
            'count': len(accepted),
            'coverage': len(accepted) / len(rows) if rows else 0,
            'precision': good / len(accepted) if accepted else None,
            'precision_interval': precision_interval(good, len(accepted)),
        },
        'reliability_bins': bins,
        'ece': sum(b['count'] * abs(b['accuracy'] - b['mean_confidence']) for b in bins) / len(rows)
        if rows and bins
        else None,
        'latency_ms_per_ticket': elapsed / len(rows) if rows else None,
        'predictions': [
            {
                'id': r['ticket_id'],
                'expected': a,
                'predicted': b,
                'confidence': float(p) if p is not None else None,
            }
            for r, a, b, p in zip(
                rows,
                expected,
                predicted,
                probabilities if probabilities is not None else [None] * len(rows),
            )
        ],
    }
