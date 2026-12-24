"""Score supplied splits without exposing holdout labels or reviewer clues to prediction."""
import argparse
import hashlib
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from time import perf_counter

from backend.scripts.import_dataset import load_csv, utc
from backend.ticket_api.analysis import Analyzer, POLICY_VERSION
from backend.ticket_api.baseline import TextBaseline
from backend.ticket_api.privacy import clean
from backend.ticket_api.storage import MemoryStore, PostgresStore, demo_sources, eligible

ROOT=Path(__file__).parents[2]
OUTPUT=ROOT/'eval/synthetic-v2'


def policy_hash():
    digest=hashlib.sha256()
    digest.update((ROOT/'backend/scripts/historical_classifier.py').read_bytes())
    for name in ('analysis.py','storage.py','baseline.py','redact.py','classification.py','provider.py','features.py','frozen_classifier.py','retrieval.py','taxonomy.py','diagnostics.py','priority.py'):
        digest.update((ROOT/'backend/ticket_api'/name).read_bytes())
    digest.update((ROOT/'backend/data/supplied/sources.json').read_bytes())
    digest.update((ROOT/'data/supplied/manifest.json').read_bytes())
    for name in ('classification_policy.json', 'taxonomy.json', 'classifier.json', 'retrieval_policy.json'):
        digest.update((ROOT/'backend/data'/name).read_bytes())
    return digest.hexdigest()


def macro_f1(expected,predicted):
    labels=sorted(set(expected))
    scores=[]
    for label in labels:
        tp=sum(a==b==label for a,b in zip(expected,predicted))
        fp=sum(a!=label and b==label for a,b in zip(expected,predicted))
        fn=sum(a==label and b!=label for a,b in zip(expected,predicted))
        scores.append(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)
    return mean(scores) if scores else None


def retrieval_metrics(ids, positives):
    if not positives:
        return None
    retrieved=set(ids[:5]) & positives
    rr=next((1/(index+1) for index,value in enumerate(ids[:5]) if value in positives),0)
    return {'recall_at_5':len(retrieved)/len(positives),'hit_at_5':int(bool(retrieved)),'mrr_at_5':rr}


class HistoricalAnalyzer(Analyzer):
    """Replay the frozen local benchmark only when evaluating offline."""

    def __init__(self, store, mode='hybrid'):
        from backend.scripts.historical_classifier import HybridClassifier
        super().__init__(store)
        self.classifier = HybridClassifier(store, mode=mode)

    def intake(self, ticket, cutoff):
        return self.classifier.classify(ticket, [], cutoff) | {'scope': 'supported'}


def evaluate(split, postgres=False, classification_mode='hybrid', provider=None):
    OUTPUT.mkdir(parents=True,exist_ok=True)
    raw=ROOT/'data/supplied'
    dataset_manifest=json.loads((raw/'manifest.json').read_text())
    master=load_csv(raw/'tickets.csv')
    gold={r['ticket_id']:r for r in master}
    reviewer={r['ticket_id']:r for r in load_csv(raw/'evaluation_key.csv')}
    inputs=load_csv(raw/f'{split}_inputs.csv')
    history=[r for r in master if r['dataset_split']=='Historical' and r['status']=='Resolved' and r['sensitivity']=='Normal']
    fingerprint=hashlib.sha256((policy_hash()+classification_mode+str(getattr(provider,'model_identity','offline'))).encode()).hexdigest()
    suffix=('-postgres' if postgres else '') + ('' if classification_mode=='hybrid' else '-'+classification_mode)
    validation_file=OUTPUT/f'validation{suffix}.json'
    if split=='test':
        if not validation_file.exists() or json.loads(validation_file.read_text())['policy_sha256']!=fingerprint:
            raise RuntimeError('Run validation with the frozen policy and same retrieval backend before test')
    store=PostgresStore(os.environ['DATABASE_URL']) if postgres else MemoryStore()
    analyzer=Analyzer(store, provider) if provider else HistoricalAnalyzer(store, classification_mode)
    baseline_cache={}
    records=[]
    skipped=0
    try:
        for row in inputs:
            if row['sensitivity']!='Normal':
                skipped+=1
                continue
            intake=datetime.fromisoformat(utc(row['created_at']))
            # Allowlist only intake fields. Gold labels and reviewer annotations stay below prediction.
            ticket=clean({'id':row['ticket_id'],'title':row['title'],'description':row['description'],
                'application':row['application'],'application_version':row['application_version'],
                'environment':row['environment'].lower(),'impact':row['business_impact'].lower(),
                'urgency':row['urgency'].lower(),'created_at':intake.isoformat()})
            available=[h for h in history if datetime.fromisoformat(utc(h['resolved_at']))<=intake]
            cache_key=tuple(h['ticket_id'] for h in available)
            if cache_key not in baseline_cache:
                baseline_cache[cache_key]=TextBaseline().fit(available)
            baseline=baseline_cache[cache_key].predict(ticket['title']+' '+ticket['description'])
            started=perf_counter()
            result=analyzer.analyze(ticket,{},intake)
            elapsed=(perf_counter()-started)*1000
            # Evaluation-only labels. Never pass these to Analyzer or TextBaseline.predict.
            truth=gold[row['ticket_id']]
            candidates=[h for h in available if h['application']==row['application'] and h['environment']==row['environment']]
            duplicate={h['ticket_id'] for h in candidates if truth['duplicate_group_id'] and h['duplicate_group_id']==truth['duplicate_group_id']}
            similar={h['ticket_id'] for h in candidates if h['root_cause_id']==truth['root_cause_id']}
            ids=[h['id'] for h in result['ticket_matches']]
            steps=[step for path in result['resolution_paths'] for step in path['steps']]
            record={'ticket_id':row['ticket_id'],'case_type':reviewer[row['ticket_id']]['case_type'],
                'expected_category':truth['category'],
                'expected_subcategory':truth['subcategory'],'predicted_subcategory':result['classification']['subcategory'],
                'baseline_subcategory':baseline[1], 'priority_correct':result['classification']['priority']==truth['priority'],
                'duplicate':retrieval_metrics(ids,duplicate),'similar':retrieval_metrics(ids,similar),
                'duplicate_eligible_positives':len(duplicate),'similar_eligible_positives':len(similar),
                'abstained':not bool(result['resolution_paths']),'paths':len(result['resolution_paths']),
                'steps':len(steps),'exact_cited_steps':sum(all(e['excerpt']==s['text'] for e in s['evidence']) for s in steps),
                'latency_ms':round(elapsed,3),'result':{key:result[key] for key in ('classification','resolution_paths','questions','diagnostics','warnings','disposition')},'retrieved_ticket_ids':ids,'retrieved_kb_ids':[h['id'] for h in result['kb_matches']]}
            records.append(record)
    finally:
        if hasattr(store,'pool'):store.pool.close()
    def aggregate_retrieval(kind):
        scored=[r[kind] for r in records if r[kind] is not None]
        return {'queries_with_eligible_positives':len(scored), 'queries_without_eligible_positives':len(records)-len(scored),
                **{metric:mean(r[metric] for r in scored) if scored else None for metric in ('recall_at_5','hit_at_5','mrr_at_5')}}
    expected=[r['expected_subcategory'] for r in records]
    accepted=[r for r in records if not r['result']['classification'].get('requires_review',True)]
    mistakes=[r for r in accepted if r['expected_subcategory']!=r['predicted_subcategory'] or
              r['expected_category']!=r['result']['classification']['category']]
    confidence_rows=[r for r in records if r['result']['classification']['confidence'] is not None]
    bins=[]
    for kind in sorted({r['result']['classification']['confidence_kind'] for r in confidence_rows}):
        for lower,upper in [(0,.2),(.2,.4),(.4,.6),(.6,.8),(.8,1.01)]:
            group=[r for r in confidence_rows if r['result']['classification']['confidence_kind']==kind and
                   lower<=r['result']['classification']['confidence']<upper]
            if group:
                bins.append({'kind':kind,'lower':lower,'upper':upper,'count':len(group),
                             'mean_confidence':mean(r['result']['classification']['confidence'] for r in group),
                             'accuracy':mean(r['expected_subcategory']==r['predicted_subcategory'] for r in group)})
    report={'split':split,'mode':'postgres-lexical' if postgres else 'memory-lexical','policy_version':POLICY_VERSION,
        'dataset_version':dataset_manifest['dataset_version'],
        'dataset_manifest_sha256':hashlib.sha256((raw/'manifest.json').read_bytes()).hexdigest(),
        'policy_sha256':fingerprint,'input_rows':len(inputs),'evaluated_normal_rows':len(records),'restricted_rows_excluded':skipped,
        'subcategory_macro_f1':macro_f1(expected,[r['predicted_subcategory'] for r in records]),
        'baseline_macro_f1':macro_f1(expected,[r['baseline_subcategory'] for r in records]),
        'classification_mode':classification_mode,
        'classification_model':getattr(provider,'model_identity',None),
        'category_macro_f1':macro_f1([r['expected_category'] for r in records],[r['result']['classification']['category'] for r in records]),
        'classification_review_rate':1-len(accepted)/len(records),
        'accepted_classifications':len(accepted),'accepted_classification_errors':len(mistakes),
        'accepted_classification_error_rate':len(mistakes)/len(accepted) if accepted else None,
        'classification_confidence_bins':bins,
        'classification_routes':dict(Counter(r['result']['classification']['route'] for r in records)),
        'classification_errors':[{'ticket_id':r['ticket_id'],'expected':r['expected_subcategory'],
                                  'predicted':r['predicted_subcategory']} for r in records if r['expected_subcategory']!=r['predicted_subcategory']],
        'classification_confusion':[
            {'expected_category':pair[0],'expected_subcategory':pair[1],
             'predicted_category':pair[2],'predicted_subcategory':pair[3],'count':count}
            for pair,count in sorted(Counter((r['expected_category'],r['expected_subcategory'],
                                             r['result']['classification']['category'],r['predicted_subcategory'])
                                            for r in records).items())],
        'classification_api_usage':{'input_tokens':sum((r['result']['classification'].get('usage') or {}).get('input_tokens',0) for r in records),
                                    'output_tokens':sum((r['result']['classification'].get('usage') or {}).get('output_tokens',0) for r in records)},
        'priority_accuracy':mean(r['priority_correct'] for r in records),
        'duplicate':aggregate_retrieval('duplicate'),'root_cause_similarity':aggregate_retrieval('similar'),
        'recommendation_abstention_rate':mean(r['abstained'] for r in records),
        'exact_citation_rate':sum(r['exact_cited_steps'] for r in records)/max(1,sum(r['steps'] for r in records)),
        'mean_analysis_ms':mean(r['latency_ms'] for r in records),
        'case_slices':{case:{'count':sum(r['case_type']==case for r in records),
                          'abstention_rate':mean(r['abstained'] for r in records if r['case_type']==case)}
                       for case in sorted({r['case_type'] for r in records})},
        'limitations':['Synthetic templated data; scores are not production generalization estimates.',
                      'No live model or real embedding quality measured. SQL vector mechanics are tested separately.',
                      'Known-incident follow-ups share events with history by design; report them separately.',
                      'Exact citation validation does not establish usefulness; analyst feedback is still required.',
                      'Diagnostic answers from evaluation_key are never revealed to the predictor.'],
        'records':records}
    (OUTPUT/f'{split}{suffix}.json').write_text(json.dumps(report,indent=2)+'\n')
    final_baseline=TextBaseline().fit(history).export()
    artifacts=ROOT/'backend/artifacts'
    artifacts.mkdir(exist_ok=True)
    (artifacts/'baseline.json').write_text(json.dumps(final_baseline)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='records'},indent=2))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split',choices=['validation','test'],required=True)
    parser.add_argument('--postgres',action='store_true')
    parser.add_argument('--classification-mode',choices=['hybrid','local','openai'],default='hybrid')
    parser.add_argument('--allow-paid-api',action='store_true',help='Explicitly enable live classification evaluation')
    parser.add_argument('--max-live-calls',type=int,default=0,help='Hard cap for this evaluation process')
    args=parser.parse_args()
    provider=None
    if args.allow_paid_api:
        if args.max_live_calls<=0 or args.classification_mode=='local':
            parser.error('Live evaluation needs a positive --max-live-calls and hybrid/openai mode')
        from backend.ticket_api.provider import OpenAIProvider
        from backend.ticket_api.classification import BudgetExceeded
        adapter=OpenAIProvider()
        if not adapter.classification_enabled:
            parser.error('Configure ENABLE_OPENAI_CLASSIFICATION, model, key and daily token budget first')
        class EvaluationProvider:
            # Only classification is exposed: no resolution or embedding calls in this evaluation.
            classification_enabled=True
            model_identity=adapter.classification_model
            remaining=args.max_live_calls
            def classify(self,*values):
                return self.call(adapter.classify, *values)
            def diagnose(self,*values):
                return self.call(adapter.diagnose, *values)
            def call(self, operation, *values):
                if self.remaining<=0:
                    raise BudgetExceeded()
                self.remaining-=1
                return operation(*values)
        provider=EvaluationProvider()
    elif args.classification_mode=='openai':
        parser.error('OpenAI-only evaluation requires --allow-paid-api and --max-live-calls')
    evaluate(args.split,args.postgres,args.classification_mode,provider)
