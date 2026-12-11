"""Rebuild balanced, explicitly synthetic v2 fixtures from the immutable v1 snapshot.

Run: python -m backend.scripts.build_dataset_v2 --publish
No network, model calls, database writes, or fabricated human reviews.
"""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from backend.scripts.import_dataset import convert

ROOT = Path(__file__).parents[2]
ARCHIVE = ROOT / 'data/archive/synthetic-v1.zip'
VERSION = 'synthetic-v2'
WORKSPACES = ['Corporate Workspace', 'Finance Workspace', 'Engineering Workspace', 'Operations Workspace']
PRIORITY_PAIRS = {
    'P1': [('High', 'High')],
    'P2': [('High', 'Medium'), ('Medium', 'High')],
    'P3': [('High', 'Low'), ('Medium', 'Medium'), ('Low', 'High')],
    'P4': [('Medium', 'Low'), ('Low', 'Medium'), ('Low', 'Low')],
}
CONTEXTS = ['the morning handover', 'a scheduled check', 'the afternoon shift', 'a routine work session']
OPENINGS = {
    'Historical': [
        'During {context}, the reporter noticed this: {symptom}',
        'Service desk notes from {context}: {symptom}',
        'The user described the interruption as follows: {symptom}',
        'Support received this report during {context}: {symptom}',
        'At {context}, the task stopped with this symptom: {symptom}',
    ],
    'Validation': [
        'Can someone investigate? {symptom}',
        'I ran into this while working today: {symptom}',
        'The team is asking for help because {symptom}',
    ],
    'Test': [
        'Please take a look when you can. {symptom}',
        'Here is what I can reproduce on my side: {symptom}',
        'This is blocking the task I was doing: {symptom}',
        'I am reporting a problem rather than requesting a change. {symptom}',
        'We need assistance with the following behavior: {symptom}',
    ],
}
IMPACT = {'High': 'Several teams are affected.', 'Medium': 'One team is affected.', 'Low': 'Only a few users are affected.'}
URGENCY = {'High': 'The task is time-critical now.', 'Medium': 'The task is needed by the end of the working day.',
           'Low': 'The task can wait for the next scheduled support window.'}


def application_pool(subcategory):
    # Fictional suites share infrastructure; business-specific modules are not universal.
    if subcategory in {'Payroll', 'Expenses'}:
        return WORKSPACES[:2]
    if subcategory in {'Build queue', 'Issue tracking'}:
        return [WORKSPACES[i] for i in [0, 2, 3]]
    if subcategory == 'ERP reporting':
        return [WORKSPACES[i] for i in [0, 1, 3]]
    return WORKSPACES


def stable_number(value):
    return int(hashlib.sha256(value.encode()).hexdigest()[:8], 16)


def write_csv(path, rows, fields):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def build(destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with ZipFile(ARCHIVE) as archive:
        original_bytes = {name: archive.read(name) for name in archive.namelist()}
        tables, fields = {}, {}
        for name in archive.namelist():
            if name.endswith('.csv'):
                reader = csv.DictReader(io.StringIO(archive.read(name).decode('utf-8-sig')))
                tables[name], fields[name] = list(reader), reader.fieldnames
    language = {}
    authoring_hashes = {}
    for name in ['language_network.json', 'language_apps.json']:
        path = ROOT / 'data/authoring' / name
        contents = json.loads(path.read_text())
        if language.keys() & contents.keys():
            raise ValueError('Overlapping language banks')
        language.update(contents)
        authoring_hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    tickets, old_articles = tables['tickets.csv'], tables['kb_articles.csv']
    labels = [r['subcategory'] for r in tables['taxonomy.csv']]
    if set(language) != set(labels):
        raise ValueError('Language banks must cover the complete taxonomy')
    for label in labels:
        for split, count in [('Historical', 5), ('Validation', 3), ('Test', 5)]:
            if len(language[label][split]) != count:
                raise ValueError(f'Invalid phrase count: {label}/{split}')
    keys = {r['ticket_id']: r for r in tables['evaluation_key.csv']}
    old_by_id = {r['kb_id']: r for r in old_articles}
    by_cause = {r['root_cause_id']: r for r in old_articles}
    unseen_ids = set()
    for index, label in enumerate(labels):
        candidates = [r for r in tickets if r['dataset_split'] == 'Test' and r['subcategory'] == label
                      and not r['duplicate_group_id']]
        existing = [r for r in candidates if keys[r['ticket_id']]['case_type'] == 'unseen cause']
        routine = [r for r in candidates if keys[r['ticket_id']]['case_type'] == 'routine']
        row = (existing or routine)[-1]
        unseen_ids.add(row['ticket_id'])
        row.update(root_cause_id=f'RCV2-{index+1:02}', root_cause=language[label]['unseen_cause'],
                   kb_article_id='', duplicate_group_id='', incident_group_id='', status='Open',
                   resolution_notes='', resolution_success='', resolution_category='', resolution_risk='',
                   resolved_at='', recommended_at='')
        keys[row['ticket_id']].update(root_cause_id=row['root_cause_id'], duplicate_group_id='',
                                     case_type='unseen cause', diagnostic_answer='',
                                     expected_behavior='Request further diagnosis or escalate; no supported resolution in corpus')

    # A duplicate report retains its incident's application, not an independently sampled one.
    incident_apps = {}
    for row in tickets:
        group = row['duplicate_group_id'] or row['incident_group_id'] or row['ticket_id']
        pool = application_pool(row['subcategory'])
        incident_apps.setdefault(group, pool[stable_number(group) % len(pool)])
        row['application'] = incident_apps[group]

    articles, article_ids = [], {}
    for original in old_articles:
        for app in application_pool(original['subcategory']):
            article = dict(original)
            identifier = f"{original['kb_id']}-W{WORKSPACES.index(app)+1}"
            article_ids[(original['kb_id'], app)] = identifier
            article.update(kb_id=identifier, application=app,
                           dataset_version=VERSION, review_status='simulated_approval_not_human_reviewed',
                           source_reference=f"data/archive/synthetic-v1.zip#kb_articles.csv/{original['kb_id']}",
                           label_source='synthetic')
            if original['superseded_by']:
                article['superseded_by'] = f"{original['superseded_by']}-W{WORKSPACES.index(app)+1}"
            articles.append(article)
    fields['kb_articles.csv'] += ['dataset_version', 'review_status', 'source_reference']
    tables['kb_articles.csv'] = articles

    counters, priority_counts = Counter(), Counter()
    fields['tickets.csv'].append('dataset_version')
    provenance = []
    for row in tickets:
        split, label = row['dataset_split'], row['subcategory']
        ordinal = counters[(split, label)]
        counters[(split, label)] += 1
        phrases = language[label][split]
        phrase_index = ordinal % len(phrases)
        phrase = phrases[phrase_index]
        frame_index = (ordinal // len(phrases)) % len(OPENINGS[split])
        old_description = row['description']
        row['title'], row['symptoms'] = phrase['title'], phrase['symptom']
        text = OPENINGS[split][frame_index].format(symptom=phrase['symptom'], context=CONTEXTS[ordinal % len(CONTEXTS)])
        if row['ticket_id'] in unseen_ids:
            text += ' ' + language[label]['unseen_detail']
            # Unseen cases must remain visible to the standard Normal-access evaluation.
            row['sensitivity'] = 'Normal'
        else:
            article = old_by_id.get(row['kb_article_id']) or by_cause.get(row['root_cause_id'])
            if article:
                clue = re.sub(r'^Can you confirm whether\s+|\?$', '', article['diagnostic_question'], flags=re.I)
                if clue.casefold() in old_description.casefold():
                    text += f' Observed during the check: {clue}.'
            case = keys.get(row['ticket_id'], {}).get('case_type')
            if case == 'clarification needed':
                text += ' I have not checked the relevant configuration yet; please ask for the needed details.'
            elif case == 'failed prior attempt':
                attempt = re.search(r'try this step: (.*?)\. I tried it', old_description)
                if not attempt:
                    raise ValueError(f"Missing attempted action for {row['ticket_id']}")
                text += f' Already attempted without resolving the symptom: {attempt.group(1)}. Please reassess before repeating it.'
        # Error codes are optional intake observations, never unique labels for every report.
        if ordinal % 2:
            row['error_code'] = ''
        if row['error_code']:
            text += f" The displayed code is {row['error_code']}."
        key = (split, row['priority'])
        pairs = PRIORITY_PAIRS[row['priority']]
        impact, urgency = pairs[priority_counts[key] % len(pairs)]
        priority_counts[key] += 1
        row['business_impact'], row['urgency'] = impact, urgency
        row['affected_users_count'] = str({'High': 100, 'Medium': 12, 'Low': 2}[impact])
        text += f" This affects {row['application']} in {row['environment']}. {IMPACT[impact]} {URGENCY[urgency]}"
        row['description'] = text
        if row['kb_article_id']:
            row['kb_article_id'] = article_ids[(row['kb_article_id'], row['application'])]
        row['label_source'] = 'synthetic'
        row['dataset_version'] = VERSION
        provenance.append({'ticket_id': row['ticket_id'], 'dataset_split': split,
                           'authoring_family': f'{label}/{split}/phrase-{phrase_index}/frame-{frame_index}',
                           'dataset_version': VERSION, 'synthetic': True,
                           'review_status': 'agent_authored_not_independently_reviewed',
                           'source_snapshot': 'data/archive/synthetic-v1.zip'})

    master = {r['ticket_id']: r for r in tickets}
    for name in ['validation_inputs.csv', 'test_inputs.csv']:
        tables[name] = [{key: master[r['ticket_id']][key] for key in fields[name]} for r in tables[name]]
    for name, rows in tables.items():
        # Never destroy actual analyst results if the seed schemas later acquire observations.
        if name in {'audit_log.csv', 'feedback.csv'} and (destination / name).exists():
            with (destination / name).open(newline='') as stream:
                if list(csv.DictReader(stream)):
                    raise ValueError(f'Refusing to overwrite observed rows in {name}')
    for name, rows in tables.items():
        if name in {'taxonomy.csv', 'audit_log.csv', 'feedback.csv'}:
            (destination / name).write_bytes(original_bytes[name])
        else:
            write_csv(destination / name, rows, fields[name])
    (destination / 'README.txt').write_bytes((ROOT / 'data/authoring/README_v2.txt').read_bytes())
    (destination / 'provenance.json').write_text(json.dumps(provenance, indent=2)+'\n')
    manifest = {'dataset_version': VERSION, 'synthetic': True,
                'source_archive_sha256': hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
                'authoring_sha256': authoring_hashes,
                'generator_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'splits': dict(Counter(r['dataset_split'] for r in tickets)),
                'balance': 'Equal subcategory counts and equal P1-P4 counts in each split; parent categories differ.',
                'unseen_test_cases': len(unseen_ids), 'knowledge_articles': len(articles),
                'unique_original_knowledge_articles': len(old_articles),
                'review_status': 'Synthetic development benchmark; no independent human or vendor validation.',
                'files_sha256': {name: hashlib.sha256((destination / name).read_bytes()).hexdigest()
                                 for name in [*tables, 'provenance.json', 'README.txt']}}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return tables, manifest


def publish(tables, manifest):
    sources = convert(tables['tickets.csv'], tables['kb_articles.csv'])
    destination = ROOT / 'backend/data/supplied'
    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'sources.json').write_text(json.dumps(sources, indent=2)+'\n')
    runtime_manifest = dict(manifest, source_count=len(sources), heldout_labels_in_runtime=False,
                            applications=sorted({r['application'] for r in tables['tickets.csv']}),
                            articles_by_approval=dict(Counter(r['approval_status'] for r in tables['kb_articles.csv'])),
                            historical_index_rule='Historical AND Resolved; resolved_at availability and query-time access filters')
    (destination / 'manifest.json').write_text(json.dumps(runtime_manifest, indent=2)+'\n')
    (ROOT / 'frontend/src/lib/catalog.json').write_text(json.dumps(runtime_manifest['applications'], indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/supplied')
    parser.add_argument('--publish', action='store_true', help='Also rebuild the local runtime sources and UI catalog')
    args = parser.parse_args()
    tables, manifest = build(args.output)
    if args.publish:
        publish(tables, manifest)
    print(json.dumps(manifest, indent=2))
