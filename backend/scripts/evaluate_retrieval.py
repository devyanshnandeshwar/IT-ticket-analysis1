"""Validate/tune lexical retrieval on unchanged cohorts; no network/model/database writes."""
import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean
from time import perf_counter

from backend.scripts.audit_splits import ROOT, audit
from backend.scripts.evaluate import HistoricalAnalyzer, retrieval_metrics
from backend.scripts.import_dataset import load_csv, utc
from backend.ticket_api.analysis import diagnostic_confirmed
from backend.ticket_api.privacy import clean
from backend.ticket_api.storage import MemoryStore, eligible, ranked, tokens


class LegacyMemoryStore(MemoryStore):
    """The original term-overlap ranker, retained solely as an offline comparator."""
    def search(self, query, filters, now, embedding=None):
        terms = tokens(query)
        # Same corrected access/time/approval/applicability cohort for both rankers.
        hits = [ranked(s,len(terms & tokens(s['title']+' '+s['text']))/max(len(terms),1),query)
                for s in self.sources if eligible(s,filters,now) and terms & tokens(s['title']+' '+s['text'])]
        hits.sort(key=lambda h:(-h['score'],h['id']))
        return [h for kind in ('kb','ticket') for h in [r for r in hits if r['source_type']==kind][:5]]


def aggregate(records):
    def retrieval(kind):
        scored = [r[kind] for r in records if r[kind] is not None]
        return {'queries_with_positives':len(scored), 'queries_without_positives':len(records)-len(scored),
                **{metric:mean(r[metric] for r in scored) if scored else None for metric in ('recall_at_5','mrr_at_5','hit_at_5')}}
    steps = sum(r['steps'] for r in records)
    paths = sum(r['paths'] for r in records)
    latency = sorted(r['latency_ms'] for r in records)
    return {'samples':len(records), 'historical_same_cause':retrieval('historical'),
            'recurring_incident':retrieval('recurring'), 'kb':retrieval('kb'),
            'recommendation_paths':paths, 'recommendation_applicability':sum(r['applicable_paths'] for r in records)/paths if paths else None,
            'citation_exact_support':sum(r['exact_citations'] for r in records)/steps if steps else None,
            'abstention_rate':mean(r['paths']==0 for r in records) if records else None,
            'latency_p50_ms':latency[len(latency)//2] if latency else None,
            'latency_p95_ms':latency[min(len(latency)-1,int(len(latency)*.95))] if latency else None,
            'records':records}


def score(store, rows, gold_sources, kb_gold, ticket_gold, candidate_limit=20):
    analyzer = HistoricalAnalyzer(store)
    records = []
    for row in rows:
        cutoff = datetime.fromisoformat(utc(row['created_at']))
        ticket = clean({key:row.get(key,'') for key in ('title','description','application','application_version')})
        ticket |= {'environment':row['environment'].lower(),'created_at':cutoff.isoformat(),
                   'impact':row['business_impact'].lower(), 'urgency':row['urgency'].lower()}
        filters = {'application':ticket['application'],'environment':ticket['environment'],'application_version':ticket['application_version'],
                   '_candidate_limit':candidate_limit}
        query = ticket['title']+' '+ticket['description']
        hint=analyzer.classifier.local(ticket,cutoff)
        if hint['scores']:
            filters['_category_hint']=hint['scores'][0]['category']
        started = perf_counter()
        hits = store.search(query,filters,cutoff)
        elapsed = (perf_counter()-started)*1000
        # Gold causes/groups are joined ONLY after retrieval. Never pass them to the ranker.
        available = [s for s in gold_sources if eligible(s,filters,cutoff)]
        same_cause = {s['id'] for s in available if s['source_type']=='ticket' and ticket_gold[s['id']]['root_cause_id']==row['root_cause_id']}
        recurring = {s['id'] for s in available if s['source_type']=='ticket' and row['duplicate_group_id'] and
                     ticket_gold[s['id']]['duplicate_group_id']==row['duplicate_group_id']}
        kb = {s['id'] for s in available if s['source_type']=='kb' and kb_gold[s['id']]['root_cause_id']==row['root_cause_id']}
        ticket_ids = [h['id'] for h in hits if h['source_type']=='ticket']
        kb_ids = [h['id'] for h in hits if h['source_type']=='kb']
        result = analyzer.analyze(ticket,filters,cutoff)
        steps = [s for p in result['resolution_paths'] for s in p['steps']]
        by_id = {s['id']:s for s in available}
        applicable = 0
        for path in result['resolution_paths']:
            references = {e['source_id'] for step in path['steps'] for e in step['evidence']}
            applicable += all(ref in kb and ref in by_id and diagnostic_confirmed(by_id[ref],ticket,query) for ref in references)
        records.append({'id':row['ticket_id'],'historical':retrieval_metrics(ticket_ids,same_cause),
                        'recurring':retrieval_metrics(ticket_ids,recurring),'kb':retrieval_metrics(kb_ids,kb),
                        'ticket_ids':ticket_ids,'kb_ids':kb_ids,'paths':len(result['resolution_paths']),
                        'applicable_paths':applicable,'steps':len(steps),
                        'exact_citations':sum(all(e['source_id'] in by_id and e['excerpt']==s['text'] and
                              e['step_index'] < len(by_id[e['source_id']]['steps']) and
                              by_id[e['source_id']]['steps'][e['step_index']]==s['text'] for e in s['evidence']) for s in steps),
                        'latency_ms':elapsed})
    return aggregate(records)


def evaluate():
    manifest = audit()
    raw = ROOT/'data/supplied'
    tickets = load_csv(raw/'tickets.csv')
    by_id = {r['ticket_id']:r for r in tickets}
    kb_gold = {r['kb_id']:r for r in load_csv(raw/'kb_articles.csv')}
    store, legacy = MemoryStore(), LegacyMemoryStore()
    sources = store.sources
    validation = [by_id[i] for i in manifest['suites']['validation_regression']['ids'] if by_id[i]['sensitivity']=='Normal']
    tuning = {}
    for count in (5,10,20,40):
        result = score(store,validation,sources,kb_gold,by_id,count)
        tuning[count] = {k:v for k,v in result.items() if k!='records'}
    def utility(count):
        metrics = tuning[count]
        return ((metrics['kb']['mrr_at_5'] or 0)+(metrics['historical_same_cause']['mrr_at_5'] or 0),-count)
    selected = max(tuning,key=utility)
    policy = {'version':'retrieval-policy-v1','corpus_version':store.corpus_version,'mode':'lexical',
              'candidate_limit':selected,'selection_split':'validation only','embedding_model':'text-embedding-3-small',
              'embedding_dimensions':1536,'semantic_procedure_gate':'confirmed source diagnostic; semantic similarity alone never authorizes a fix',
              'dense_and_fused':'unavailable: no frozen embedding corpus; no paid API calls made'}
    # Freeze the retrieval configuration before test evaluation.
    (ROOT/'backend/data/retrieval_policy.json').write_text(json.dumps(policy,indent=2)+'\n')
    suites = {}
    for name in ('validation_regression','exposed_regression','independent_test','recurring_incident_test','chronological_test'):
        rows = [by_id[i] for i in manifest['suites'][name]['ids'] if by_id[i]['sensitivity']=='Normal']
        suites[name] = {'legacy_overlap':score(legacy,rows,sources,kb_gold,by_id,selected),
                        'bm25':score(store,rows,sources,kb_gold,by_id,selected)}
    challenges = json.loads((ROOT/'eval/retraining/challenges.json').read_text())
    challenge_results = []
    analyzer = HistoricalAnalyzer(store)
    for case in challenges['cases']:
        started=perf_counter()
        result=analyzer.analyze(case['ticket'],{},datetime.fromisoformat('2026-12-10T00:00:00+00:00'))
        matched = bool(result['resolution_paths']) if case['expect']=='reviewed_path' else bool(not result['resolution_paths'] and result['questions'])
        challenge_results.append({'id':case['id'],'expect':case['expect'],'passed':matched,
                                  'paths':len(result['resolution_paths']),'requires_review':result['classification']['requires_review'],
                                  'category':result['classification']['category'],'questions':result['questions'],
                                  'latency_ms':(perf_counter()-started)*1000})
    report = {'challenges':challenge_results,'policy':policy,'validation_tuning':tuning,'suites':suites,
              'postgres':'not run: no disposable database used; migration and seeding intentionally not executed',
              'dense':'not measured: no pinned embedding vectors available', 'fused':'not measured: dense branch unavailable',
              'reranker':'not added: no measured dense/fused baseline or latency benefit to justify it',
              'limitations':['Synthetic cause IDs judge relevance after retrieval; no independent KB technical or human citation review.',
                  'Both rankers use identical corrected safety filters; this isolates ranking, not the old unsafe approval behavior.',
                  'Latency measures local search only; no embedding API/network or generator latency.',
                  'Each query uses its actual intake time. Independent/chronological suites remain exposed synthetic subsets.']}
    path = ROOT/'eval/retraining/retrieval.json'
    path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'candidate_limit':selected,'test':{k:{x:y for x,y in v.items() if x!='records'} for k,v in suites['exposed_regression'].items()}},indent=2))
    return report


if __name__=='__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    evaluate()
