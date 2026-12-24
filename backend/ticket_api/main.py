import asyncio
import hashlib
import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from .analysis import Analyzer
from .taxonomy import load_taxonomy, valid_label
from .models import AnalyzeInput, ClassificationReviewInput, ContextInput, FeedbackInput, Filters, OutcomeInput, TicketInput
from .privacy import clean
from .storage import Conflict, MemoryStore, PostgresStore


def create_app(store=None, clock=None, provider=None):
    clock = clock or (lambda: datetime.now(timezone.utc))
    configure_provider = store is None
    if store is None:
        if os.getenv('DATABASE_URL'):
            store = PostgresStore(os.environ['DATABASE_URL'])
        elif os.getenv('APP_MODE') == 'demo':
            store = MemoryStore()
        else:
            raise RuntimeError('DATABASE_URL is required. APP_MODE=demo explicitly enables disposable local storage.')
    if configure_provider and provider is None and os.getenv('OPENAI_API_KEY'):
        from .provider import OpenAIProvider
        provider = OpenAIProvider()
    analyzer = Analyzer(store, provider)

    @asynccontextmanager
    async def lifespan(app):
        yield
        if hasattr(store, 'pool'):
            store.pool.close()

    app = FastAPI(title='IT Ticket Assistant', version='1.0.0', lifespan=lifespan)
    origins = [value.strip() for value in os.getenv('CORS_ORIGINS', 'http://localhost:3000').split(',') if value.strip()]
    if '*' in origins:
        raise RuntimeError('CORS_ORIGINS must contain exact frontend origins')
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                       allow_methods=['GET', 'POST'], allow_headers=['Authorization', 'Content-Type', 'Idempotency-Key'])

    def session(authorization: Annotated[str | None, Header()] = None):
        if not authorization or not authorization.startswith('Bearer '):
            raise HTTPException(401, 'Start a demo session first')
        digest = hashlib.sha256(authorization[7:].encode()).hexdigest()
        row = store.get('sessions', digest)
        if not row or datetime.fromisoformat(row['expires_at']) <= clock():
            raise HTTPException(401, 'Session expired; start a new session')
        return digest

    Session = Annotated[str, Depends(session)]
    Key = Annotated[str, Header(alias='Idempotency-Key', min_length=8, max_length=100)]

    def owned(table, row_id, sid):
        row = store.get(table, row_id)
        if not row or row.get('session_id') != sid:
            raise HTTPException(404, 'Record not found')
        return row

    def write(sid, key, route, payload, action):
        try:
            return store.atomic(sid, key, {'route': route, 'input': payload}, action)
        except Conflict as exc:
            raise HTTPException(409, str(exc)) from exc

    def filters_from_params(application='', category='', environment='', status='', assignment_group='', date_from=None, date_to=None):
        try:
            return Filters(application=application, category=category, environment=environment, status=status,
                           assignment_group=assignment_group, date_from=date_from, date_to=date_to).model_dump(mode='json')
        except ValidationError as exc:
            raise HTTPException(422, 'Invalid filters or date range') from exc

    @app.get('/health')
    def health():
        try:
            if not store.ready():
                raise RuntimeError('Evidence is not seeded')
        except Exception as exc:
            raise HTTPException(503, 'Storage or evidence is unavailable') from exc
        return {'status': 'ok', 'storage': store.kind, 'synthetic_only': True, 'ai_configured': provider is not None}

    @app.post('/api/v1/sessions', status_code=201)
    def new_session():
        token = secrets.token_urlsafe(32)
        sid = hashlib.sha256(token.encode()).hexdigest()
        expires = (clock() + timedelta(hours=24)).isoformat()
        store.save('sessions', {'id': sid, 'session_id': sid, 'expires_at': expires})
        return {'token': token, 'expires_at': expires, 'scope': 'synthetic-demo'}

    budget_lock = asyncio.Lock()
    last_read, snapshot = None, None

    async def budget_snapshot():
        nonlocal last_read, snapshot
        async with budget_lock:
            now = clock().astimezone(timezone.utc)
            if last_read and last_read.date() == now.date() and now - last_read < timedelta(seconds=1):
                return snapshot
            enabled = getattr(provider, 'classification_enabled', False)
            snapshot = {
                'provider': getattr(provider, 'name', 'AI'),
                'model': provider.classification_model if enabled else None,
                'limit': provider.classification_daily_tokens if enabled else 0,
                'used': await run_in_threadpool(store.budget_usage, now.date().isoformat()) if enabled else 0,
                'resets_at': (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
            }
            last_read = now
            return snapshot

    @app.get('/api/v1/budget')
    async def budget(sid: Session, stream: bool = False):
        if not stream:
            return await budget_snapshot()
        expiry = datetime.fromisoformat((await run_in_threadpool(store.get, 'sessions', sid))['expires_at'])

        async def events():
            while clock() < expiry:
                yield f'data: {json.dumps(await budget_snapshot())}\n\n'
                await asyncio.sleep(2)

        return StreamingResponse(events(), media_type='text/event-stream',
                                 headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})

    @app.get('/api/v1/taxonomy')
    def taxonomy(sid: Session):
        return load_taxonomy()

    @app.post('/api/v1/tickets', status_code=201)
    def create_ticket(body: TicketInput, sid: Session, key: Key):
        payload = clean(body.model_dump())
        def action():
            return store.save('tickets', payload | {'id': str(uuid4()), 'session_id': sid,
                'created_at': clock().isoformat(), 'recommended_at': None, 'resolved_at': None, 'status': 'open', 'simulated': True})
        fingerprint = body.model_dump(exclude={'category_hint'} if not body.category_hint else set())
        return write(sid, key, 'create-ticket', fingerprint, action)

    @app.get('/api/v1/tickets')
    def tickets(sid: Session):
        return {'items': sorted(store.list('tickets', sid), key=lambda r: r['created_at'], reverse=True)}

    @app.get('/api/v1/tickets/{ticket_id}')
    def ticket(ticket_id: str, sid: Session):
        return owned('tickets', ticket_id, sid)

    @app.post('/api/v1/tickets/{ticket_id}/context')
    def update_context(ticket_id: str, body: ContextInput, sid: Session, key: Key):
        def action():
            ticket = owned('tickets', ticket_id, sid)
            if ticket['resolved_at']:
                raise HTTPException(409, 'Reopen the ticket before changing context')
            ticket.update(clean(body.model_dump(exclude_unset=True)))
            return store.save('tickets', ticket)
        return write(sid, key, f'context:{ticket_id}', body.model_dump(exclude_unset=True), action)

    @app.post('/api/v1/tickets/{ticket_id}/analyses', status_code=201)
    def analyze(ticket_id: str, body: AnalyzeInput, sid: Session, key: Key):
        def action():
            t = owned('tickets', ticket_id, sid)
            if t['handling_mode'] != 'assisted':
                raise HTTPException(409, 'Manual cohort cannot use AI analysis; use search')
            if t['resolved_at']:
                raise HTTPException(409, 'Reopen the ticket before a new analysis')
            analysis_input = t | {'diagnostic_answers': body.diagnostic_answers}
            result = analyzer.analyze(analysis_input, clean(body.filters.model_dump(mode='json')), clock())
            timestamp = clock().isoformat()
            result |= {'id': str(uuid4()), 'session_id': sid, 'ticket_id': ticket_id, 'created_at': timestamp,
                       'input_snapshot': analysis_input}
            result['analysis_id'] = result['id']
            store.save('analyses', result)
            if result['resolution_paths'] and not t['recommended_at']:
                t['recommended_at'] = timestamp
                store.save('tickets', t)
            return result
        return write(sid, key, f'analyze:{ticket_id}', body.model_dump(mode='json'), action)

    @app.get('/api/v1/tickets/{ticket_id}/analyses')
    def analyses(ticket_id: str, sid: Session):
        owned('tickets', ticket_id, sid)
        return {'items': sorted([r for r in store.list('analyses', sid) if r['ticket_id'] == ticket_id], key=lambda r: r['created_at'], reverse=True)}

    @app.get('/api/v1/search')
    def search(sid: Session, q: Annotated[str, Query(min_length=2, max_length=1000)],
               application: str = '', category: str = '', environment: str = '', status: str = '',
               assignment_group: str = '', date_from: str | None = None, date_to: str | None = None):
        filters = filters_from_params(application, category, environment, status, assignment_group, date_from, date_to)
        return {'items': store.search(clean(q), clean(filters), clock()), 'retrieval_mode': 'lexical', 'notice': 'Related candidates, not confirmed duplicates.'}

    @app.post('/api/v1/analyses/{analysis_id}/feedback', status_code=201)
    def feedback(analysis_id: str, body: FeedbackInput, sid: Session, key: Key):
        def action():
            run = owned('analyses', analysis_id, sid)
            valid = {'classification': ['classification'], 'match': [h['id'] for h in run['ticket_matches'] + run['kb_matches']],
                     'path': [p['id'] for p in run['resolution_paths']]}
            if body.target_id not in valid[body.target_type]:
                raise HTTPException(422, 'Feedback target must belong to this analysis')
            return store.save('feedback', clean(body.model_dump()) | {'id': str(uuid4()), 'session_id': sid,
                'analysis_id': analysis_id, 'ticket_id': run['ticket_id'], 'created_at': clock().isoformat()})
        return write(sid, key, f'feedback:{analysis_id}', body.model_dump(), action)

    @app.post('/api/v1/tickets/{ticket_id}/outcomes', status_code=201)
    def outcome(ticket_id: str, body: OutcomeInput, sid: Session, key: Key):
        def action():
            t = owned('tickets', ticket_id, sid)
            if (body.event == 'resolved') == bool(t['resolved_at']):
                raise HTTPException(409, 'Ticket is already in that state')
            timestamp = clock().isoformat()
            t.update(resolved_at=timestamp if body.event == 'resolved' else None,
                     status='resolved' if body.event == 'resolved' else 'open', simulated=body.simulated)
            store.save('tickets', t)
            return store.save('outcomes', clean(body.model_dump()) | {'id': str(uuid4()), 'session_id': sid,
                'ticket_id': ticket_id, 'created_at': timestamp})
        return write(sid, key, f'outcome:{ticket_id}', body.model_dump(), action)

    @app.get('/api/v1/analyses/{analysis_id}/classification-reviews')
    def classification_reviews(analysis_id: str, sid: Session):
        owned('analyses', analysis_id, sid)
        rows = [r for r in store.list('feedback', sid) if r['analysis_id'] == analysis_id and 'decision' in r]
        return {'items': sorted(rows, key=lambda r: r['created_at'], reverse=True)}

    @app.post('/api/v1/analyses/{analysis_id}/classification-reviews', status_code=201)
    def classification_review(analysis_id: str, body: ClassificationReviewInput, sid: Session, key: Key):
        def action():
            run = owned('analyses', analysis_id, sid)
            predicted = {k: run['classification'][k] for k in ('category', 'subcategory')}
            confirmed = None
            if body.decision == 'confirmed':
                if body.category or body.subcategory or not valid_label(**predicted):
                    raise HTTPException(422, 'Confirm a known predicted label, or submit a correction')
                confirmed = predicted
            elif body.decision == 'corrected':
                if not valid_label(body.category, body.subcategory):
                    raise HTTPException(422, 'Choose a valid category and subcategory pair')
                confirmed = {'category': body.category, 'subcategory': body.subcategory}
            elif body.category or body.subcategory:
                raise HTTPException(422, 'An information request must not confirm a label')
            return store.save('feedback', {'id': str(uuid4()), 'session_id': sid,
                'analysis_id': analysis_id, 'ticket_id': run['ticket_id'], 'created_at': clock().isoformat(),
                'target_type': 'classification', 'target_id': 'classification', 'decision': body.decision,
                'predicted_classification': predicted, 'confirmed_classification': confirmed,
                'comment': clean(body.note), 'verdict': {'confirmed': 'useful', 'corrected': 'incorrect', 'needs_information': 'unresolved'}[body.decision]})
        return write(sid, key, f'classification-review:{analysis_id}', body.model_dump(), action)

    @app.get('/api/v1/analyses/{analysis_id}/audit')
    def audit(analysis_id: str, sid: Session):
        run = owned('analyses', analysis_id, sid)
        return {'analysis': run, 'ticket': owned('tickets', run['ticket_id'], sid),
                'feedback': [f for f in store.list('feedback', sid) if f['analysis_id'] == analysis_id],
                'outcomes': [o for o in store.list('outcomes', sid) if o['ticket_id'] == run['ticket_id']]}

    @app.get('/api/v1/metrics')
    def metrics(sid: Session, simulated: bool = True):
        rows = store.list('tickets', sid)
        cohorts = {}
        for mode in ('manual', 'assisted'):
            selected = [r for r in rows if r['handling_mode'] == mode]
            resolved = [r for r in selected if r['resolved_at'] and r['simulated'] == simulated]
            durations = [(datetime.fromisoformat(r['resolved_at']) - datetime.fromisoformat(r['created_at'])).total_seconds() for r in resolved]
            cohorts[mode] = {'total': len(selected), 'resolved': len(resolved),
                             'mttr_seconds': sum(durations) / len(durations) if durations else None}
        baseline, assisted = cohorts['manual']['mttr_seconds'], cohorts['assisted']['mttr_seconds']
        improvement = (baseline - assisted) / baseline * 100 if baseline and assisted is not None else None
        return {'cohorts': cohorts, 'improvement_percent': improvement, 'simulated': simulated,
                'notice': 'Session-only descriptive comparison; small or unmatched cohorts do not establish causal improvement. Open/reopened tickets are excluded.'}

    return app
