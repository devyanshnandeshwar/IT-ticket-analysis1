"""Offline classifier comparison, grouped selection and frozen-artifact packaging.

The supplied data cannot support grouped CV. Candidates are therefore shadow
experiments, never promoted using test results or row-wise calibration.
"""
import argparse
import hashlib
import json
import math
import platform
import re
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC
import sklearn
import joblib

from backend.scripts.audit_splits import ROOT, SEED, audit
from backend.scripts.calibrate_classifier import wilson_lower
from backend.scripts.import_dataset import load_csv, utc
from backend.ticket_api.baseline import TextBaseline
from backend.ticket_api.features import FEATURE_VERSION, intake_text, intake_tokens
from backend.ticket_api.privacy import clean
from backend.ticket_api.storage import corpus_fingerprint, demo_sources


def grouped_folds(rows, groups, n_splits=3):
    labels = np.array([r['subcategory'] for r in rows])
    group_ids = np.array([groups[r['ticket_id']] for r in rows])
    per_class = defaultdict(set)
    for label, group in zip(labels, group_ids):
        per_class[label].add(group)
    if min(map(len, per_class.values()), default=0) < n_splits:
        raise ValueError(f'Need at least {n_splits} independent groups per class; do not split authored variants')
    folds = list(StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=SEED).split(labels, labels, group_ids))
    for train, heldout in folds:
        if set(labels[train]) != set(labels) or set(labels[heldout]) != set(labels):
            raise ValueError('Grouped folds lack classes; more independent groups are required')
        assert set(group_ids[train]).isdisjoint(group_ids[heldout])
    return folds


def acceptance_policy(probabilities, correct, min_samples=20, target=.9):
    chosen, accepted = None, []
    for threshold in sorted(set(probabilities)):
        group = [bool(ok) for p, ok in zip(probabilities, correct) if p >= threshold]
        if len(group) >= min_samples and wilson_lower(sum(group), len(group)) >= target:
            chosen, accepted = float(threshold), group
            break
    count, successes = len(accepted), sum(accepted)
    # Wilson upper bound by complement; empty observations have no estimated precision.
    interval = [wilson_lower(successes, count), 1-wilson_lower(count-successes, count)] if count else None
    return {'threshold': chosen, 'minimum_samples': min_samples, 'target_precision_lower_bound': target,
            'selection_samples': len(correct), 'accepted_samples': count, 'accepted_errors': count-successes,
            'coverage': count/len(correct) if len(correct) else 0,
            'precision': successes/count if count else None, 'precision_interval': interval}


def pipeline(kind, c=1.0):
    features = FeatureUnion([
        ('word', TfidfVectorizer(tokenizer=intake_tokens, token_pattern=None, lowercase=False,
                                 ngram_range=(1, 2), sublinear_tf=True, max_features=30000)),
        ('char', TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5), sublinear_tf=True, max_features=40000))])
    estimator = LogisticRegression(C=c, max_iter=1500, random_state=SEED) if kind == 'logistic' else LinearSVC(C=c, random_state=SEED)
    return Pipeline([('features', features), ('classifier', estimator)])


def fit_candidate(kind, rows, groups, c=1.0, calibrate=True):
    x = [clean(intake_text(r)) for r in rows]
    y = [r['subcategory'] for r in rows]
    base = pipeline(kind, c)
    if calibrate:
        folds = grouped_folds(rows, groups)
        # Entire text pipeline is cloned/fitted inside each calibration training fold.
        model = CalibratedClassifierCV(base, method='sigmoid', cv=folds, ensemble=True, n_jobs=1)
    else:
        model = base
    return model.fit(x, y)


def select_candidate(rows, groups):
    folds = grouped_folds(rows, groups)
    scores = []
    for kind in ('logistic', 'svm'):
        for c in (.5, 2.0):
            values = []
            for training, heldout in folds:
                inner_rows = [rows[i] for i in training]
                # A valid outer CV is not enough: calibration also needs grouped inner folds.
                model = fit_candidate(kind, inner_rows, groups, c)
                pred = model.predict([clean(intake_text(rows[i])) for i in heldout])
                values.append(float(f1_score([rows[i]['subcategory'] for i in heldout], pred, average='macro', zero_division=0)))
            scores.append({'kind': kind, 'C': c, 'macro_f1': float(np.mean(values)), 'folds': values})
    return max(scores, key=lambda s: (s['macro_f1'], s['kind'] == 'logistic', -s['C'])), scores


def model_predictions(model, rows):
    texts = [clean(intake_text(r)) for r in rows]
    if isinstance(model, TextBaseline):
        scored = [model.predict_scores(text) for text in texts]
        return [s[0]['subcategory'] if s else 'unknown' for s in scored], [s[0]['probability'] if s else 0 for s in scored]
    predictions = list(model.predict(texts)) if texts else []
    # SVM margins must never be labelled probabilities when grouped calibration is unavailable.
    confidence = list(model.predict_proba(texts).max(axis=1)) if texts and hasattr(model, 'predict_proba') else None
    return predictions, confidence


def metrics(model, rows, labels, threshold=None):
    started = perf_counter()
    predicted, probabilities = model_predictions(model, rows)
    elapsed = (perf_counter()-started)*1000
    expected = [r['subcategory'] for r in rows]
    correctness = [a == b for a, b in zip(expected, predicted)]
    accepted = [i for i, p in enumerate(probabilities or []) if threshold is not None and p >= threshold]
    good = sum(correctness[i] for i in accepted)
    bins = []
    for lower in (0, .2, .4, .6, .8):
        indexes = [i for i, p in enumerate(probabilities or []) if lower <= p < (1.000001 if lower==.8 else round(lower+.2,1))]
        if indexes:
            bins.append({'lower': lower, 'count': len(indexes), 'mean_confidence': float(np.mean([probabilities[i] for i in indexes])),
                         'accuracy': float(np.mean([correctness[i] for i in indexes]))})
    return {'samples': len(rows), 'evaluated_classes':sorted(set(expected)), 'missing_evaluation_classes':sorted(set(labels)-set(expected)),
            'observed_label_macro_f1':float(f1_score(expected,predicted,labels=sorted(set(expected)),average='macro',zero_division=0)) if rows else None,
            'macro_f1': float(f1_score(expected, predicted, labels=labels, average='macro', zero_division=0)) if rows else None,
            'per_class': classification_report(expected, predicted, labels=labels, output_dict=True, zero_division=0) if rows else {},
            'acceptance': {'count': len(accepted), 'coverage': len(accepted)/len(rows) if rows else 0,
                           'precision': good/len(accepted) if accepted else None,
                           'precision_interval': [wilson_lower(good,len(accepted)),1-wilson_lower(len(accepted)-good,len(accepted))] if accepted else None},
            'reliability_bins': bins, 'ece': sum(b['count']*abs(b['accuracy']-b['mean_confidence']) for b in bins)/len(rows) if rows and bins else None,
            'latency_ms_per_ticket': elapsed/len(rows) if rows else None,
            'predictions': [{'id': r['ticket_id'], 'expected': a, 'predicted': b, 'confidence': float(p) if p is not None else None}
                            for r, a, b, p in zip(rows, expected, predicted, probabilities if probabilities is not None else [None]*len(rows))]}


def train(output=None):
    output = Path(output or ROOT / 'backend/artifacts/retraining')
    output.mkdir(parents=True, exist_ok=True)
    report_dir = ROOT / 'eval/retraining'
    report_dir.mkdir(parents=True, exist_ok=True)
    manifest = audit()
    manifest_bytes = (json.dumps(manifest, indent=2)+'\n').encode()
    (report_dir / 'split-manifest.json').write_bytes(manifest_bytes)
    rows = load_csv(ROOT / 'data/supplied/tickets.csv')
    by_id = {r['ticket_id']: r for r in rows}
    groups = {r['id']: r['group'] for r in manifest['records']}
    training = [by_id[i] for i in manifest['suites']['training']['ids']]
    taxonomy = json.loads((ROOT / 'backend/data/taxonomy.json').read_text())
    labels = sorted(r['subcategory'] for r in taxonomy['labels'])
    choice, cv_scores, blocked = None, [], None
    try:
        if manifest['missing_training_labels']:
            raise ValueError('No eligible training rows for '+', '.join(manifest['missing_training_labels'])+'; accessible labels also lack independent groups for calibration')
        choice, cv_scores = select_candidate(training, groups)
    except ValueError as exc:
        blocked = str(exc)
    baseline = TextBaseline().fit([r | {'title': clean(r['title']), 'description': clean(r['description'])} for r in training])
    models = {'baseline': baseline}
    for kind in ('logistic', 'svm'):
        models[kind] = fit_candidate(kind, training, groups, c=choice['C'] if choice and choice['kind']==kind else 1.0,
                                     calibrate=choice is not None)
    threshold_ids = set(manifest['suites']['chronological_validation']['ids']) & set(manifest['suites']['independent_validation']['ids'])
    validation = [by_id[i] for i in sorted(threshold_ids)]
    policy = acceptance_policy([], [])
    if choice:
        predicted, probabilities = model_predictions(models[choice['kind']], validation)
        policy = acceptance_policy(probabilities, [a==r['subcategory'] for a, r in zip(predicted, validation)])
    policy['reason'] = blocked or 'Calibrated training-only grouped predictions; validation-only threshold selection'
    # Save before any test inference. Nothing after this point can change model/threshold choice.
    metadata = {'version': 'classifier-artifact-v1', 'feature_version': FEATURE_VERSION, 'taxonomy': taxonomy,
                'split_manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(), 'seed': SEED,
                'training_ids': [r['ticket_id'] for r in training], 'training_rows': len(training),
                'training_available_at': manifest['training_available_at'], 'calibration_available_at': manifest['threshold_available_at'],
                'python': platform.python_version(), 'sklearn': sklearn.__version__,
                'preprocessing': {'input_fields':['title','description'],'word_ngrams':[1,2],'char_ngrams':[3,5],
                                  'word_tokenizer':'intake_tokens; no stopword removal','privacy':'clean before fit and predict'},
                'corpus_version': corpus_fingerprint(demo_sources()),
                'code_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in
                               ('backend/scripts/train_classifier.py','backend/ticket_api/features.py','backend/ticket_api/baseline.py')},
                'selected_model': choice, 'cv': cv_scores, 'missing_training_labels':manifest['missing_training_labels'], 'promotion_blocked': blocked,
                'acceptance_policy': policy, 'synthetic': True}
    for name, model in models.items():
        path = output / f'{name}.joblib'
        joblib.dump({'metadata': metadata | {'model_name': name}, 'model': model}, path, compress=3)
        (output / f'{name}.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest()+'\n')
    # A safe JSON baseline is the reproducible default fallback; no pickle loading needed.
    baseline_bundle = metadata | {'model_name': 'baseline', 'model': baseline.export(), 'acceptance_policy': acceptance_policy([], [])}
    baseline_bundle['acceptance_policy']['reason'] = 'Baseline is uncalibrated; grouped calibration unavailable'
    (output / 'baseline.json').write_text(json.dumps(baseline_bundle, indent=2, sort_keys=True)+'\n')
    comparisons = {}
    for name, suite in manifest['suites'].items():
        if name == 'training':
            continue
        accessible = [by_id[i] for i in suite['ids'] if by_id[i]['sensitivity']=='Normal']
        cohort = [r for r in accessible if utc(r['created_at']) > manifest['training_available_at']]
        if name.startswith('chronological'):
            cutoff = manifest['training_available_at'] if name.endswith('validation') else manifest['threshold_available_at']
            cohort = [r for r in cohort if utc(r['created_at']) > cutoff]
        comparisons[name] = {'temporal_exclusions': [r['ticket_id'] for r in accessible if r not in cohort], 'ids': [r['ticket_id'] for r in cohort], 'models': {
            kind: metrics(model, cohort, labels, threshold=policy['threshold'] if choice and kind==choice['kind'] else None)
            for kind, model in models.items()}}
    # Measure the explicit application shortcut on exactly the same corrected cohorts.
    application_labels = defaultdict(lambda: defaultdict(int))
    for row in training:
        application_labels[row['application']][row['subcategory']] += 1
    application_only = {}
    for name, comparison in comparisons.items():
        cohort = [by_id[i] for i in comparison['ids']]
        predicted = [max(application_labels[r['application']], key=application_labels[r['application']].get) for r in cohort]
        application_only[name] = {'samples': len(cohort), 'macro_f1': float(f1_score([r['subcategory'] for r in cohort], predicted,
                                     labels=labels, average='macro', zero_division=0)) if cohort else None}
    def scrub(row):
        row = dict(row)
        for key in ('title','description'):
            text = row[key]
            for field in ('application','environment'):
                if row.get(field):
                    text = re.sub(re.escape(row[field]), 'context', text, flags=re.I)
            row[key] = re.sub(r'\b[A-Z]{2,8}-\d{2,6}\b', 'code', text)
        return row
    scrubbed_training = [scrub(r) for r in training]
    ablated_model = fit_candidate('logistic',scrubbed_training,groups,calibrate=False)
    shortcut_ablation = {name: metrics(ablated_model,[scrub(by_id[i]) for i in comparison['ids']],labels)
                         for name,comparison in comparisons.items()}
    report = {'metadata': metadata, 'comparisons': comparisons, 'application_only': application_only, 'application_environment_code_wording_ablation':shortcut_ablation,
              'limitations': ['No valid grouped selection/calibration on supplied data; shadow candidate probabilities are uncalibrated.',
                  'All test cohorts are already exposed. Independent cohorts are only group-disjoint subsets, not new data.',
                  'Payroll has no access-eligible training rows; all models cover only 19 labels. Fixed-taxonomy macro-F1 includes zero for absent evaluation classes.',
                  'Structured application/assignment/outcome fields are excluded; application/error-code wording in intake may remain shortcuts.',
                  'No candidate promotion based on test results. SVM calibration will run only when nested grouped folds are feasible.']}
    (report_dir / 'classification.json').write_text(json.dumps(report, indent=2)+'\n')
    (output / 'metadata.json').write_text(json.dumps(metadata, indent=2)+'\n')
    print(json.dumps({'selected_model': choice, 'promotion_blocked': blocked, 'training_rows': len(training),
                      'threshold_validation_rows': len(validation), 'acceptance_policy': policy, 'artifacts': str(output)}, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    train(parser.parse_args().output)
