"""Hybrid classification with explicit provenance, temporal boundaries and abstention."""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .baseline import TextBaseline
from .diagnostics import DiagnosticCheck, Scope, ticket_facts, ticket_has_excerpt
from .features import intake_text
from .privacy import clean
from .priority import PrioritySignals
from .taxonomy import (
    DATA as DATA,
    digest as digest,
    load_taxonomy as load_taxonomy,
    valid_label as valid_label,
)

VERSION = 'hybrid-classification-v1'


class ModelDecision(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    category: str = Field(max_length=100)
    subcategory: str = Field(max_length=100)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str] = Field(max_length=5)
    ticket_excerpt: str = Field(max_length=500)
    needs_clarification: bool
    missing_information: list[str] = Field(max_length=3)
    explanation: str = Field(max_length=500)
    priority_signals: PrioritySignals | None = None
    scope: Scope | None = None
    diagnostic_checks: dict[str, DiagnosticCheck] = Field(default_factory=dict, max_length=5)


class BudgetExceeded(Exception):
    pass


class HybridClassifier:
    def __init__(self, store, policy=None, mode='hybrid'):
        if mode not in ('hybrid', 'local', 'openai'):
            raise ValueError('Unknown classification mode')
        self.mode = mode
        self.store = store
        self.taxonomy = load_taxonomy()
        self.taxonomy_sha256 = digest(self.taxonomy)
        policy_path = DATA / 'classification_policy.json'
        self.policy = (
            policy
            if policy is not None
            else (json.loads(policy_path.read_text()) if policy_path.exists() else {})
        )

        self.frozen = None
        configured = os.getenv('CLASSIFIER_ARTIFACT')
        default = DATA / 'classifier.json'
        custom_sources = getattr(store, 'custom_sources', False)
        artifact = (
            Path(configured)
            if configured
            else (default if not custom_sources and default.exists() else None)
        )
        if artifact:
            from .frozen_classifier import FrozenClassifier

            self.frozen = FrozenClassifier(artifact)
            self.startup = None
        elif custom_sources:
            # Explicit disposable fixtures/bootstrap only; never fit in local()/classify().
            sources = store.training_sources(datetime.max.replace(tzinfo=timezone.utc))
            rows = [
                {
                    'id': s['id'],
                    'title': s['title'],
                    'description': s.get('intake_description', s['text']),
                    'category': s['category'],
                    'subcategory': s['subcategory'],
                }
                for s in sources
                if valid_label(s['category'], s['subcategory'])
            ]
            rows.sort(key=lambda r: r['id'])
            self.startup = {
                'model': TextBaseline().fit(rows),
                'training_rows': len(rows),
                'training_sha256': hashlib.sha256(
                    json.dumps(rows, sort_keys=True).encode()
                ).hexdigest(),
                'available_at': max(
                    [datetime.fromisoformat(s['available_at']) for s in sources]
                    + [datetime.min.replace(tzinfo=timezone.utc)]
                ),
            }
        else:
            self.startup = None

    def local(self, ticket, cutoff):
        if self.frozen:
            metadata = self.frozen.metadata
            if metadata.get('corpus_version') and metadata['corpus_version'] != getattr(
                self.store, 'corpus_version', None
            ):
                return self.frozen.unavailable('classifier_corpus_mismatch')
            return self.frozen.predict(ticket, cutoff)
        if not self.startup:
            return {'scores': [], 'training_sha256': digest([]), 'training_rows': 0}
        snapshot = self.startup
        scores = (
            snapshot['model'].predict_scores(intake_text(ticket))
            if snapshot['available_at'] <= cutoff
            else []
        )
        return {
            'scores': scores,
            'training_sha256': snapshot['training_sha256'],
            'training_rows': snapshot['training_rows'],
        }

    def calibrated(self, local, cutoff):
        if local.get('frozen'):
            return (
                local['scores'][0]['probability']
                if local.get('calibrated') and local['scores']
                else None
            )
        policy = self.policy
        if (
            policy.get('version', VERSION) != VERSION
            or policy.get('training_sha256') != local['training_sha256']
            or policy.get('taxonomy_sha256') != self.taxonomy_sha256
            or not policy.get('calibration_available_at')
            or datetime.fromisoformat(policy['calibration_available_at']) > cutoff
        ):
            return None
        raw = local['scores'][0]['probability']
        for bucket in policy.get('bins', []):
            if bucket['lower'] <= raw < bucket['upper'] and bucket['count'] >= 20:
                # Smoothed empirical accuracy within a validation bin; not a guarantee for this ticket.
                return (bucket['correct'] + 1) / (bucket['count'] + 2)
        return None

    def classify(self, ticket, hits, cutoff, provider=None, diagnostic_candidates=()):
        ticket = clean(ticket)
        local = self.local(ticket, cutoff)
        top = local['scores'][0] if local['scores'] else None
        sources = [
            h
            for h in hits
            if (h['source_type'] == 'ticket' or h.get('reviewed'))
            and valid_label(h['category'], h['subcategory'])
        ]
        sources.sort(key=lambda h: (-h['score'], h['id']))
        label = (top['category'], top['subcategory']) if top else ('unknown', 'unknown')
        # Preserve a useful evidence-based suggestion when the local model lacks vocabulary/history.
        if top is None and sources:
            label = (sources[0]['category'], sources[0]['subcategory'])
        evidence_ids = [h['id'] for h in sources if (h['category'], h['subcategory']) == label][:5]
        supported = bool(sources) and (sources[0]['category'], sources[0]['subcategory']) == label
        calibrated = self.calibrated(local, cutoff) if top else None
        threshold = self.policy.get('threshold')
        confident = (
            local.get('automatic_accepted', False)
            if local.get('frozen')
            else (
                calibrated is not None and threshold is not None and top['probability'] >= threshold
            )
        )
        accepted = confident if local.get('frozen') else confident and supported
        reason = (
            'supported_local'
            if confident and supported
            else (
                'evidence_disagreement'
                if top and sources and not supported
                else 'no_supporting_evidence'
                if not supported
                else 'uncalibrated_or_uncertain'
            )
        )
        result = dict(
            category=label[0],
            subcategory=label[1],
            confidence=calibrated
            if calibrated is not None
            else (top['probability'] if top else None),
            confidence_kind=(
                'grouped calibrated probability (synthetic)'
                if local.get('frozen')
                else 'validation-bin estimate (synthetic)'
            )
            if calibrated is not None
            else ('uncalibrated local probability' if top else 'not available'),
            raw_local_probability=top['probability'] if top else None,
            route='local' if top else 'retrieval',
            routing_reason=reason,
            requires_review=not accepted,
            automatic_accepted=bool(accepted),
            resolution_evidence_confidence='unverified' if supported else 'unavailable',
            evidence_strength='supported' if supported else 'limited',
            evidence_ids=evidence_ids,
            ticket_excerpt='',
            missing_information=[],
            basis='Historical text classifier with retrieved evidence.',
            model=local.get('model_name', 'multinomial-naive-bayes') if top else None,
            usage=None,
            policy_version=VERSION,
            taxonomy_version=self.taxonomy['version'],
            training_sha256=local['training_sha256'],
            training_rows=local['training_rows'],
            calibration_sha256=(
                digest(self.frozen.metadata['acceptance_policy'])
                if self.frozen
                else digest(self.policy)
            )
            if calibrated is not None
            else None,
        )
        result['mode'] = self.mode
        if (
            not result['requires_review'] and self.mode != 'openai'
            and ticket.get('impact') and ticket.get('urgency') and not diagnostic_candidates
        ):
            return result
        if (
            self.mode == 'local'
            or provider is None
            or not getattr(provider, 'classification_enabled', hasattr(provider, 'classify'))
        ):
            result['routing_reason'] += ':openai_disabled'
            return result
        result['requires_review'] = True
        result['automatic_accepted'] = False
        raw = None
        try:
            checks = {h['id']: h for h in diagnostic_candidates[:5]}
            # Keep diagnostic cards in context even when many historical tickets ranked higher.
            prompt_sources = {h['id']: h for h in [*checks.values(), *sources[:5]]}
            raw = provider.classify(
                ticket, [source | {'assess_diagnostic': key in checks} for key, source in prompt_sources.items()],
                self.taxonomy, self.store.reserve_classification_tokens, self.store.release_classification_tokens
            )
            decision = ModelDecision.model_validate(
                {k: v for k, v in raw.items() if k not in ('model', 'usage')}
            )
            # Resolve citations to the original ticket before considering a procedure.
            fact_text = dict(enumerate(ticket_facts(ticket), 1))
            grounded_checks = {}
            for source_id, check in decision.diagnostic_checks.items():
                if source_id not in checks:
                    continue
                quote = fact_text.get(check.fact_index, '')
                if check.status in ('unclear', 'irrelevant') or len(quote) >= 8:
                    grounded_checks[source_id] = {'source_id': source_id, 'status': check.status, 'ticket_excerpt': quote}
            # Priority and diagnostics have separate evidence rules and survive a rejected category.
            result.update(
                provider_model=raw['model'],
                priority_signals=decision.priority_signals.model_dump() if decision.priority_signals else None,
                diagnostic_checks=grounded_checks,
            )
            grounded = ticket_has_excerpt(ticket, decision.ticket_excerpt)
            if decision.scope in ('needs_information', 'invalid_request') or grounded:
                result['scope'] = decision.scope
            unknown = (decision.category, decision.subcategory) == ('unknown', 'unknown')
            if not unknown and not valid_label(decision.category, decision.subcategory):
                result['validation_issue'] = 'taxonomy_pair'
                raise ValueError('Invalid taxonomy pair')
            if any(
                ref not in prompt_sources
                or (prompt_sources[ref]['category'], prompt_sources[ref]['subcategory'])
                != (decision.category, decision.subcategory)
                for ref in decision.evidence_ids
            ):
                result['validation_issue'] = 'citation_reference'
                raise ValueError('Invalid evidence reference')
            if decision.ticket_excerpt and not grounded:
                result['validation_issue'] = 'classification_excerpt'
                raise ValueError('Excerpt not found in ticket')
            if not unknown and not decision.evidence_ids and not grounded:
                result['validation_issue'] = 'missing_classification_evidence'
                raise ValueError('Classification requires cited input or evidence')
            if unknown and not decision.needs_clarification and result.get('scope') not in ('invalid_request', 'out_of_scope'):
                result['validation_issue'] = 'unqualified_unknown'
                raise ValueError('Unknown classification requires clarification')
            result.update(
                category=decision.category,
                subcategory=decision.subcategory,
                confidence=decision.confidence,
                confidence_kind='uncalibrated model self-report',
                route='openai',
                model=raw['model'],
                usage=raw.get('usage'),
                routing_reason=reason,
                requires_review=True,
                automatic_accepted=False,
                evidence_ids=decision.evidence_ids,
                ticket_excerpt=decision.ticket_excerpt,
                evidence_strength='limited',
                missing_information=decision.missing_information,
                basis=decision.explanation,
                calibration_sha256=None,
            )
            if decision.needs_clarification:
                result['routing_reason'] = 'needs_clarification'
            # An uncalibrated model cannot promote itself to accepted status.
            return clean(result)
        except BudgetExceeded:
            result['routing_reason'] = 'budget_exhausted'
        except (ValueError, TypeError, KeyError):
            result['routing_reason'] = 'provider_invalid_response'
            result.setdefault('validation_issue', 'response_format')
        except Exception as exc:
            status_code = getattr(exc, 'status_code', None)
            result['routing_reason'] = 'provider_rate_limited' if status_code == 429 else 'provider_unavailable'
            if isinstance(status_code, int):
                result['provider_http_status'] = status_code
        if isinstance(raw, dict):
            result['usage'] = raw.get('usage')
        return clean(result)
