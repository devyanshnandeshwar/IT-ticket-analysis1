"""Fit local confidence bins and a routing threshold using validation labels only."""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from backend.scripts.import_dataset import load_csv, utc
from backend.scripts.historical_classifier import DATA, VERSION, HybridClassifier
from backend.ticket_api.storage import MemoryStore

ROOT = Path(__file__).parents[2]


def wilson_lower(correct, count):
    if not count:
        return 0
    z = 1.96
    p = correct / count
    return (p + z*z/(2*count) - z*math.sqrt(p*(1-p)/count + z*z/(4*count*count))) / (1 + z*z/count)


def fit_policy(records, min_samples=20, target_precision=0.9):
    bins = []
    for lower, upper in [(0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)]:
        group = [r for r in records if lower <= r['probability'] < upper]
        bins.append({'lower': lower, 'upper': upper, 'count': len(group), 'correct': sum(r['correct'] for r in group)})
    candidates = sorted({r['probability'] for r in records if r['supported']})
    threshold = None
    accepted = []
    for value in candidates:
        group = [r for r in records if r['supported'] and r['probability'] >= value]
        if len(group) >= min_samples and wilson_lower(sum(r['correct'] for r in group), len(group)) >= target_precision:
            threshold, accepted = value, group
            break
    return {'bins': bins, 'threshold': threshold, 'selection_samples': len(records),
            'accepted_samples': len(accepted), 'accepted_errors': sum(not r['correct'] for r in accepted),
            'minimum_samples': min_samples, 'target_precision_lower_bound': target_precision,
            'observed_precision_lower_bound': wilson_lower(sum(r['correct'] for r in accepted), len(accepted))}


def calibrate():
    store = MemoryStore()
    engine = HybridClassifier(store, policy={})
    training = store.training_sources(datetime.now(timezone.utc))
    train_end = max(datetime.fromisoformat(s['available_at']) for s in training)
    rows = load_csv(ROOT / 'data/supplied/tickets.csv')
    # Splits overlap in time. Earlier validation tickets cannot calibrate a later trained model.
    validation = [r for r in rows if r['dataset_split'] == 'Validation' and r['sensitivity'] == 'Normal'
                  and datetime.fromisoformat(utc(r['created_at'])) > train_end]
    records = []
    for row in validation:
        ticket = {'title': row['title'], 'description': row['description']}
        local = engine.local(ticket, train_end)
        if not local['scores']:
            continue
        best = local['scores'][0]
        hits = store.search(row['title']+' '+row['description'],
                            {'application': row['application'], 'environment': row['environment'].lower()},
                            datetime.fromisoformat(utc(row['created_at'])))
        hits = [h for h in hits if h['source_type'] == 'ticket' or h.get('reviewed')]
        hits.sort(key=lambda h: (-h['score'], h['id']))
        pair = (best['category'], best['subcategory'])
        records.append({'probability': best['probability'], 'correct': pair == (row['category'], row['subcategory']),
                        'supported': bool(hits) and pair == (hits[0]['category'], hits[0]['subcategory'])})
    policy = fit_policy(records)
    snapshot = engine.local({'description': ''}, train_end)
    policy.update(version=VERSION, training_sha256=snapshot['training_sha256'], taxonomy_sha256=engine.taxonomy_sha256,
                  training_rows=snapshot['training_rows'], training_available_at=train_end.isoformat(),
                  calibration_available_at=max(utc(max(r['created_at'], r['resolved_at'] or r['created_at'])) for r in validation),
                  validation_rows_excluded_for_time_or_scope=sum(r['dataset_split']=='Validation' for r in rows)-len(validation),
                  limitations=['Synthetic validation-bin estimate, not calibrated production certainty.',
                               'Threshold selected on these validation rows; evaluate it on untouched data.',
                               'OpenAI self-reports are not calibrated by this policy.',
                               'Confidence bins are shared across labels; class-specific calibration needs more data.',
                               'Replay assumes supplied validation labels were available by the final validation timestamp.'])
    (DATA / 'classification_policy.json').write_text(json.dumps(policy, indent=2)+'\n')
    print(json.dumps(policy, indent=2))


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    calibrate()
