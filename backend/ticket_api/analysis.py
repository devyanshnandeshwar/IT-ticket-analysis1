import re
from collections import Counter
from datetime import datetime

from .classification import HybridClassifier
from .diagnostics import SCOPE_MESSAGES, diagnostic_status, offline_scope, ticket_has_excerpt
from .priority import assess_priority, priority as priority
from .storage import tokens


POLICY_VERSION = 'supplied-dataset-hybrid-v4-diagnostics'


def diagnostic_confirmed(source, ticket, query):
    return diagnostic_status(source, ticket, query) == 'confirmed'


class Analyzer:
    def __init__(self, store, provider=None):
        self.store, self.provider = store, provider
        self.classifier = HybridClassifier(store)

    def analyze(self, ticket, filters, now):
        query = ticket.get('title', '') + ' ' + ticket['description']
        query_tokens = tokens(query)
        facts = '\n'.join(ticket.get(field) or '' for field in ('title', 'description', 'business_context'))
        effective = dict(filters)
        for field in ('application', 'environment', 'application_version'):
            if ticket.get(field):
                effective[field] = ticket[field]
        cutoff = min(now, datetime.fromisoformat(ticket['created_at'])) if ticket.get('created_at') else now
        embedding, retrieval_mode = None, 'lexical'
        if self.provider and hasattr(self.provider, 'embed'):
            try:
                embedding = self.provider.embed(query)
            except Exception:
                retrieval_mode = 'lexical (embedding unavailable)'
        retrieval_filters = dict(effective)
        retrieval_filters['_excluded_source_ids'] = [key for key,value in ticket.get('diagnostic_answers',{}).items() if value=='no']
        hint = self.classifier.local(ticket,cutoff)
        if hint['scores']:
            retrieval_filters['_category_hint'] = hint['scores'][0]['category']
        hits = self.store.search(query, retrieval_filters, cutoff, embedding=embedding)
        if embedding and self.store.kind == 'postgres':
            retrieval_mode = 'hybrid' if any(h.get('semantic_match') for h in hits) else 'lexical (no semantic matches)'
        candidates = [h for h in hits if h.get('reviewed') and h.get('steps') and
                      (h['source_type'] == 'kb' or h.get('status') == 'resolved') and
                      h.get('resolution_success') is not False and
                      (query_tokens & tokens(h['title'] + ' ' + h['text']) or
                       (h.get('semantic_match') and (h.get('diagnostic_question') or h.get('diagnostic_clue')))) and
                      (not h.get('required_terms') or set(h['required_terms']) & query_tokens)]
        classification = self.classifier.classify(ticket, hits, cutoff, self.provider, candidates)
        scope = classification.pop('scope', None) or offline_scope(facts, candidates, ticket)
        priority_signals = classification.pop('priority_signals', None)
        proposed_checks = classification.pop('diagnostic_checks', [])
        check_counts = Counter(check['source_id'] for check in proposed_checks)
        checks = {
            check['source_id']: check for check in proposed_checks
            if check_counts[check['source_id']] == 1 and (
                (check['status'] == 'unclear' and not check['ticket_excerpt'])
                or (len(check['ticket_excerpt']) >= 8 and ticket_has_excerpt(ticket, check['ticket_excerpt']))
            )
        }
        scope_message = SCOPE_MESSAGES.get(scope)
        if scope != 'supported':
            hits, candidates, checks = [], [], {}
            classification.update(category='unknown', subcategory='unknown', confidence=None,
                                  confidence_kind='not available', requires_review=True,
                                  automatic_accepted=False, evidence_strength='limited',
                                  evidence_ids=[], ticket_excerpt='', basis=scope_message)
        assessment = assess_priority(ticket, priority_signals) if scope in ('supported', 'out_of_scope') else assess_priority({})
        if scope == 'invalid_request':
            assessment.update(basis=scope_message, missing_information=[])
        classification.update(priority=assessment['priority'], priority_assessment=assessment)

        questions, diagnostics, eligible, warnings = [], [], [], []
        pending, owner_escalation = [], False
        subcategory = classification['subcategory']
        topics = {subcategory}
        if classification['route'] != 'openai':
            mentioned = {row['subcategory'] for row in self.classifier.taxonomy['labels']
                         if re.search(rf"\b{re.escape(row['subcategory'].casefold())}\b", query.casefold())}
            topics = mentioned or topics
        for source in candidates:
            check = checks.get(source['id'])
            status = diagnostic_status(source, ticket, facts, check)
            if status == 'already_failed':
                pending.insert(0, f"{source['id']} repeats a reported failed action. Investigate why it failed or contact {source['assignment_group']}.")
                continue
            if status == 'contradicted':
                continue
            if status != 'confirmed' and not check and source['subcategory'] not in topics:
                continue
            versions = source.get('applicable_versions', [])
            if versions and ticket.get('application_version') not in versions:
                pending.append(f"Confirm application version. {source['id']} supports only {', '.join(versions)}.")
                continue
            if status == 'unclear':
                question = source.get('diagnostic_question') or 'What did you observe when the issue occurred?'
                diagnostics.append({'source_id': source['id'], 'question': question})
                continue
            if (source.get('required_permissions', 'Authorized user') != 'Authorized user'
                    or source.get('risk_level', 'Low') != 'Low'):
                warnings.append(f"{source['id']} requires service-owner review; escalate to {source['assignment_group']}.")
                owner_escalation = True
                continue
            eligible.append(source)
        for source in hits:
            if source['subcategory'] != subcategory or source['source_type'] != 'ticket':
                continue
            if source.get('resolution_success') is False:
                warnings.append(f"{source['id']} records an unsuccessful prior attempt; it is not a verified fix.")
            if source.get('resolution_category') == 'Workaround':
                warnings.append(f"{source['id']} records temporary relief, not a durable resolution.")
        classification['resolution_evidence_confidence'] = 'diagnostically_supported' if eligible else 'unavailable'
        fallback = [{'source_id': h['id'], 'step_indexes': list(range(len(h['steps'])))} for h in eligible[:2]]
        proposals = fallback
        provider_name, model = 'extractive', None
        insufficient, unavailable = not bool(eligible), False
        if (eligible and ticket.get('environment') and ticket.get('application') and self.provider
                and hasattr(self.provider, 'generate') and getattr(self.provider, 'enable_resolution_generation', True)):
            try:
                result, provider_name, model = self.provider.generate(ticket, eligible)
                if not isinstance(result, dict) or not isinstance(result.get('recommendations'), list):
                    raise ValueError('Invalid provider response')
                insufficient = bool(result.get('insufficient_evidence', False)) or insufficient
                proposals = result['recommendations']
                score = result.get('confidence')
                if isinstance(score, (int, float)) and not isinstance(score, bool) and 0 <= score <= 1:
                    insufficient = insufficient or score < 0.6
            except Exception:
                provider_name, unavailable, proposals = 'extractive (provider unavailable)', True, fallback
        paths, used = [], set()
        by_id = {h['id']: h for h in eligible}
        if not insufficient and ticket.get('environment') and ticket.get('application'):
            for proposal in proposals[:3]:
                if not isinstance(proposal, dict) or not isinstance(proposal.get('source_id'), str):
                    continue
                source = by_id.get(proposal['source_id'])
                if not source or source['id'] in used:
                    continue
                indexes = proposal.get('step_indexes', [])
                if not isinstance(indexes, list) or not indexes or any(type(i) is not int or i < 0 or i >= len(source['steps']) for i in indexes):
                    continue
                # Preserve the entire approved sequence: a model cannot omit prerequisites.
                if set(indexes) != set(range(len(source['steps']))):
                    continue
                used.add(source['id'])
                steps = [{'text': text, 'evidence': [{'source_id': source['id'], 'source_version': source['version'],
                          'excerpt': text, 'step_index': index}]} for index, text in enumerate(source['steps'])]
                paths.append({'id': f'path-{source["id"]}', 'title': source['title'], 'steps': steps,
                              'verification': source.get('verification', 'Verify the reported symptom is resolved.'),
                              'requires_human_review': True})
        if scope == 'supported' and not paths and not owner_escalation:
            if not ticket.get('environment'):
                questions.append('Which environment is affected?')
            if not ticket.get('application'):
                questions.append('Which application or service is affected?')
            questions.extend(pending[:1])
            diagnostics = [] if pending else diagnostics[:1]
            questions.extend(d['question'] for d in diagnostics)
            if not questions:
                questions.extend(classification['missing_information'][:1])
            if not questions:
                group = next((label['default_group'] for label in self.classifier.taxonomy['labels']
                              if label['subcategory'] == subcategory), 'the support owner')
                questions.append(f'Provide the exact symptom and steps already attempted, or contact {group} for review.')
        else:
            diagnostics = []
        if scope != 'invalid_request':
            questions.extend(assessment['missing_information'])
        if scope == 'invalid_request' or scope == 'out_of_scope':
            disposition = 'unsupported'
        elif paths:
            disposition = 'review'
        else:
            disposition = 'escalate' if owner_escalation else 'clarify'
        return {'classification': classification,
                'ticket_matches': [h for h in hits if h['source_type'] == 'ticket'],
                'kb_matches': [h for h in hits if h['source_type'] == 'kb'],
                'resolution_paths': paths, 'questions': list(dict.fromkeys(questions)),
                'diagnostics': diagnostics, 'warnings': warnings,
                'disposition': disposition, 'scope': scope, 'scope_message': scope_message,
                'diagnostic_checks': list(checks.values()),
                'filters': effective, 'evidence_as_of': cutoff.isoformat(), 'policy_version': POLICY_VERSION,
                'corpus_version': hits[0].get('corpus_version') if hits else getattr(self.store,'corpus_version',None),
                'retrieval_mode': retrieval_mode, 'provider': provider_name, 'model': model,
                'degraded': unavailable or not self.provider,
                'notice': 'Synthetic demo evidence. Suggestions require analyst review; no actions are executed.'}
