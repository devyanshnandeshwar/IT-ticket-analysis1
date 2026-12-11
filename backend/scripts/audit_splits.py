"""Reproducible connected-component audit; never rewrites the exposed source splits."""
import argparse
import hashlib
import json
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from backend.scripts.import_dataset import load_csv, utc
from backend.ticket_api.features import intake_text

ROOT = Path(__file__).parents[2]
SEED = 20261211
GROUPING_RULES = ['transitive union of nonempty duplicate_group_id and incident_group_id',
                  'identical normalized titles or symptoms join authored phrase variants across frames',
                  'identical normalized intake text; empty keys never join records']


def sha(value):
    return hashlib.sha256(value).hexdigest()


def normalize(text):
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split())


def group_rows(rows):
    parents = {r['ticket_id']: r['ticket_id'] for r in rows}
    if len(parents) != len(rows):
        raise ValueError('Duplicate ticket IDs')
    def find(key):
        while parents[key] != key:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key
    seen = {}
    for row in sorted(rows, key=lambda r: r['ticket_id']):
        for kind, value in [('duplicate', row.get('duplicate_group_id', '')),
                            ('incident', row.get('incident_group_id', '')),
                            ('title', normalize(row.get('title', ''))),
                            ('symptom', normalize(row.get('symptoms', ''))),
                            ('intake', normalize(intake_text(row)))]:
            if not value:
                continue
            key = (kind, value)
            if key in seen:
                a, b = sorted((find(row['ticket_id']), find(seen[key])))
                parents[b] = a
            else:
                seen[key] = row['ticket_id']
    return {key: find(key) for key in sorted(parents)}


def distribution(rows):
    return {'rows': len(rows), 'subcategory': dict(sorted(Counter(r['subcategory'] for r in rows).items())),
            'priority': dict(sorted(Counter(r['priority'] for r in rows).items())),
            'access': dict(Counter(r['sensitivity'] for r in rows))}


def audit(raw=None):
    raw = Path(raw or ROOT / 'data/supplied')
    rows = sorted(load_csv(raw / 'tickets.csv'), key=lambda r: r['ticket_id'])
    groups = group_rows(rows)
    train = [r for r in rows if r['dataset_split'] == 'Historical' and r['status'] == 'Resolved' and r['sensitivity'] == 'Normal']
    train_groups = {groups[r['ticket_id']] for r in train}
    train_end = max(utc(r['resolved_at']) for r in train)
    val = [r for r in rows if r['dataset_split'] == 'Validation']
    test = [r for r in rows if r['dataset_split'] == 'Test']
    independent_val = [r for r in val if groups[r['ticket_id']] not in train_groups]
    independent_test = [r for r in test if groups[r['ticket_id']] not in train_groups]
    chronological_val = [r for r in val if r['sensitivity'] == 'Normal' and utc(r['created_at']) > train_end and r['resolved_at']]
    calibration_end = max([utc(r['resolved_at']) for r in chronological_val] + [train_end])
    chronological_test = [r for r in test if r['sensitivity'] == 'Normal' and utc(r['created_at']) > calibration_end]
    def suite(items, status='synthetic development cohort'):
        return {'ids': [r['ticket_id'] for r in items], 'distribution': distribution(items), 'benchmark_status': status}
    by_label = defaultdict(set)
    for row in train:
        by_label[row['subcategory']].add(groups[row['ticket_id']])
    expected_labels={r['subcategory'] for r in load_csv(raw/'taxonomy.csv')}
    missing_labels=sorted(expected_labels-set(by_label))
    independent_groups = {label: len(by_label[label]) for label in sorted(expected_labels)}
    all_groups = defaultdict(list)
    for row in rows:
        all_groups[groups[row['ticket_id']]].append(row)
    crossing = {key: sorted({r['dataset_split'] for r in value}) for key, value in all_groups.items()
                if len({r['dataset_split'] for r in value}) > 1}
    records = [{'id': r['ticket_id'], 'original_split': r['dataset_split'], 'group': groups[r['ticket_id']],
                'row_sha256': sha(json.dumps(r, sort_keys=True).encode()), 'intake_sha256': sha(normalize(intake_text(r)).encode()),
                'created_at': utc(r['created_at']), 'label_available_at': utc(r['resolved_at']) if r['resolved_at'] else None,
                'sensitivity': r['sensitivity'], 'exclusions': ([] if r['sensitivity'] == 'Normal' else ['restricted']) +
                (['shared_training_group'] if r['dataset_split'] != 'Historical' and groups[r['ticket_id']] in train_groups else [])}
               for r in rows]
    return {'version': 'classifier-rag-audit-v1', 'seed': SEED, 'source_sha256': {p.name: sha(p.read_bytes()) for p in
                [raw / 'tickets.csv', raw / 'provenance.json', raw / 'test_inputs.csv', raw / 'validation_inputs.csv']},
            'grouping_rules': GROUPING_RULES, 'raw_counts': dict(Counter(r['dataset_split'] for r in rows)),
            'target': {'training': 900, 'validation': 200, 'test': 200, 'per_subcategory': [45, 10, 10], 'per_priority': [225, 50, 50]},
            'target_feasible': not missing_labels and not crossing and min(independent_groups.values(), default=0) >= 3,
            'infeasibility': 'Restricted Payroll history is unavailable. Each accessible label has one connected historical phrase/incident component linked to exposed test; exact quotas require splitting related variants or adding new data.',
            'grouped_cv_feasible': min(independent_groups.values(), default=0) >= 3,
            'missing_training_labels':missing_labels, 'training_groups_per_label': independent_groups, 'groups': len(all_groups), 'cross_split_groups': crossing,
            'training_available_at': train_end, 'threshold_available_at': calibration_end,
            'suites': {'training': suite(train), 'validation_regression': suite(val),
                'exposed_regression': suite(test, 'exposed synthetic regression benchmark'),
                'independent_validation': suite(independent_val),
                'independent_test': suite(independent_test, 'exposed synthetic regression subset'),
                'recurring_incident_validation': suite([r for r in val if r not in independent_val]),
                'recurring_incident_test': suite([r for r in test if r not in independent_test], 'exposed recurring-incident regression subset'),
                'chronological_validation': suite(chronological_val), 'chronological_test': suite(chronological_test, 'exposed chronological regression subset')},
            'records': records, 'limitations': ['Grouping uses authored wording and incident IDs, not independent human adjudication.',
                'Source splits and timestamps are unchanged. No reshuffle creates an unseen test.',
                'Independent means no connected training phrase/incident group; root causes and authoring process can still be shared.',
                'Unresolved labels have no trustworthy availability time and are excluded from threshold fitting.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'eval/retraining/split-manifest.json')
    args = parser.parse_args()
    report = audit()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ['raw_counts', 'target_feasible', 'grouped_cv_feasible', 'training_available_at', 'threshold_available_at']}))
    print(json.dumps({k: v['distribution']['rows'] for k, v in report['suites'].items()}))


if __name__ == '__main__':
    main()
