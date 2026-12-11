"""Import the user-supplied archive with an explicit allowlist and no holdout leakage."""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

from backend.ticket_api.privacy import clean

ROOT = Path(__file__).parents[2]
FILES = ('tickets.csv','kb_articles.csv','taxonomy.csv','validation_inputs.csv','test_inputs.csv','evaluation_key.csv','audit_log.csv','feedback.csv','README.txt')


def utc(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc).isoformat()


def convert(tickets, articles):
    sources = []
    for article in articles:
        steps = [s.strip() for s in re.split(r'(?:^|\s)\d+\.\s+', article['steps']) if s.strip()]
        clue = re.sub(r'^Can you confirm whether\s+|\?$', '', article['diagnostic_question'], flags=re.I)
        sources.append(dict(id=article['kb_id'], source_type='kb', version=article['last_reviewed'],
            title=article['title'], text=article['symptoms'], category=article['category'], subcategory=article['subcategory'],
            application=article['application'], environment='*', status='approved', assignment_group=article['owner_group'],
            available_at=utc(article['last_reviewed']), created_at=utc(article['last_reviewed']),
            visibility='demo' if article['sensitivity']=='Normal' else 'private',
            reviewed=article['approval_status']=='Approved' and not article['superseded_by'],
            approval_status=article['approval_status'], superseded_by=article['superseded_by'],
            steps=steps, verification=steps[-1] if steps else '', synthetic=True,
            applicable_versions=[v.strip() for v in article['applicable_versions'].split(',') if v.strip()],
            diagnostic_question=article['diagnostic_question'], diagnostic_clue=clue,
            required_permissions=article['required_permissions'], risk_level=article['risk_level'],
            review_note='Approval and review metadata are simulated in the supplied dataset.'))
    for row in tickets:
        if row['dataset_split']!='Historical' or row['status']!='Resolved':
            continue
        sources.append(dict(id=row['ticket_id'],source_type='ticket',version=row.get('dataset_version', '1'),title=row['title'],
            text=' '.join([row['description'],row['symptoms'],row['error_code']]),category=row['category'],subcategory=row['subcategory'],
            application=row['application'],environment=row['environment'].lower(),status='resolved',assignment_group=row['assignment_group'],
            created_at=utc(row['created_at']), available_at=utc(row['resolved_at']),
            visibility='demo' if row['sensitivity']=='Normal' else 'private', reviewed=False,
            steps=[], verification='', synthetic=True, application_version=row['application_version'],
            resolution_notes=row['resolution_notes'], resolution_success=row['resolution_success']=='true',
            resolution_category=row['resolution_category'], kb_article_id=row['kb_article_id'],
            review_note='Historical outcome evidence only. Resolved status does not establish a durable successful fix.'))
    return clean(sources)


def load_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def import_zip(path):
    raw = ROOT/'data/supplied'
    raw.mkdir(parents=True,exist_ok=True)
    with ZipFile(path) as archive:
        if any(archive.getinfo(name).file_size > 20_000_000 for name in FILES):
            raise ValueError('Unexpectedly large dataset member')
        for name in FILES:
            # Fixed member names; never extract arbitrary paths or execute archive contents.
            (raw/name).write_bytes(archive.read(name))
    tickets, articles = load_csv(raw/'tickets.csv'), load_csv(raw/'kb_articles.csv')
    splits = Counter(t['dataset_split'] for t in tickets)
    ids = [t['ticket_id'] for t in tickets]
    if len(ids)!=len(set(ids)):
        raise ValueError('Duplicate master ticket IDs')
    for split,filename in [('Validation','validation_inputs.csv'),('Test','test_inputs.csv')]:
        inputs=load_csv(raw/filename)
        if {r['ticket_id'] for r in inputs}!={r['ticket_id'] for r in tickets if r['dataset_split']==split}:
            raise ValueError(f'{split} IDs do not match master split')
        prohibited={'category','subcategory','priority','root_cause_id','duplicate_group_id','resolution_notes','resolved_at','kb_article_id'}
        if inputs and prohibited & set(inputs[0]):
            raise ValueError('Held-out input contains labels or post-outcome data')
    sources=convert(tickets,articles)
    destination=ROOT/'backend/data/supplied'
    destination.mkdir(parents=True,exist_ok=True)
    (destination/'sources.json').write_text(json.dumps(sources,indent=2)+'\n')
    manifest={'archive_sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest(), 'splits':dict(splits),
        'source_count':len(sources),'articles_by_approval':dict(Counter(a['approval_status'] for a in articles)),
        'applications':sorted({t['application'] for t in tickets if t['dataset_split']=='Historical'}),
        'historical_index_rule':'Historical AND Resolved; availability is resolved_at; Normal visibility only at query time',
        'heldout_labels_in_runtime':False,'synthetic':True}
    (destination/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (ROOT/'frontend/src/lib/catalog.json').write_text(json.dumps(manifest['applications'],indent=2)+'\n')
    print(json.dumps(manifest,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    import_zip(parser.parse_args().archive)
