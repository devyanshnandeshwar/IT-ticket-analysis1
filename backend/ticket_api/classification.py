"""Provider-only intake. No retrieval until a supported incident is established."""

from pydantic import BaseModel, ConfigDict, Field

from .diagnostics import Scope, intake_guard, ticket_has_excerpt
from .privacy import clean
from .priority import PrioritySignals
from .taxonomy import load_taxonomy, valid_label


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
    scope: Scope


class BudgetExceeded(Exception):
    pass


def intake(ticket, store, provider):
    ticket = clean(ticket)
    scope = intake_guard(ticket)
    result = dict(
        category='unknown', subcategory='unknown', confidence=None, confidence_kind='not available',
        route='intake' if scope else 'pending', routing_reason=scope or 'provider_disabled',
        requires_review=True, automatic_accepted=False, evidence_strength='limited',
        evidence_ids=[], ticket_excerpt='', missing_information=[], basis='', model=None, usage=None,
        policy_version='provider-intake-v1', taxonomy_version=load_taxonomy()['version'],
    )
    if scope:
        return result | {'scope': scope}
    if getattr(provider, 'classification_enabled', hasattr(provider, 'classify')):
        result = _review(ticket, [], store, provider, result, 'provider_intake')
    if result['route'] != 'openai' or not result.get('scope'):
        result.update(scope='pending_review', route='pending', priority_signals=None)
        if result['routing_reason'] in ('provider_intake', 'needs_clarification'):
            result['routing_reason'] = 'provider_invalid_response'
    elif result['scope'] == 'supported' and result['category'] == 'unknown':
        result['scope'] = 'needs_information'
    return result


def _review(ticket, sources, store, provider, result, reason):
    raw = None
    try:
        prompt_sources = {h['id']: h for h in sources[:5]}
        raw = provider.classify(ticket, list(prompt_sources.values()), load_taxonomy(),
                                store.reserve_classification_tokens, store.release_classification_tokens)
        decision = ModelDecision.model_validate(
            {k: v for k, v in raw.items() if k not in ('model', 'usage')}
        )
        result.update(
            provider_model=raw['model'],
            priority_signals=decision.priority_signals.model_dump() if decision.priority_signals else None,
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
