"""Ground priority suggestions in current incident facts and the priority matrix."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .diagnostics import ticket_facts, ticket_has_excerpt
from .privacy import clean

LEVELS = ('high', 'medium', 'low')
QUESTIONS = {
    'impact': 'Who is affected, how many people, and which business activity is blocked?',
    'urgency': 'Is there a working workaround, and when must service be restored?',
}


# A symptom or user count alone can't establish how urgently service must be restored.
_URGENCY_CUE = re.compile(
    r"\b(?:deadline|immediate(?:ly)?|today|tomorrow|tonight|eod|"
    r"within (?:\d+|a few|an?) (?:minutes?|hours?|days?|weeks?)|"
    r"by (?:noon|midnight|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"workaround|no (?:other |working )?(?:alternate|alternative|backup)|"
    r"can (?:still )?(?:wait|work|continue)|(?:cannot|can't) (?:work|resume|begin)|"
    r"work (?:cannot|can't|must) (?:begin|start|continue|resume)|locked out now)\b",
    re.IGNORECASE,
)
_UNREPORTED = re.compile(
    r"\b(?:unknown|unclear|unconfirmed|not (?:yet |been )?(?:known|reported|stated|provided|confirmed)|"
    r"no (?:information|details)|(?:can't|cannot) (?:confirm|tell))\b",
    re.IGNORECASE,
)
_TEMPORARY_WORK = re.compile(
    r"^(?:temporary (?:[\w-]+ ){0,3}(?:lets?|allows?) (?:us|me|the team) "
    r"(?:to )?(?:work|continue)\b|(?:we|i|the team) can (?:still )?(?:work|continue) "
    r"\b[^.!?]*\b(?:using|with|via|through) (?:a |the |our )?temporary\b)",
    re.IGNORECASE,
)
_WORKAROUND_LIMIT = re.compile(
    r"\b(?:deadline|immediate(?:ly)?|expires?|fails?|failed|never|not|no|cannot|can't|"
    r"if|might|may|used to|minutes?)\b",
    re.IGNORECASE,
)
_URGENT_CONFLICT = re.compile(
    r"\b(?:deadline|immediate(?:ly)?|no (?:working |other )?(?:workaround|alternative|backup)|"
    r"(?:cannot|can't|must) (?:work|resume|continue|begin)|"
    r"work (?:cannot|can't|must) (?:resume|continue|begin)|"
    r"workaround (?:failed|stopped working|no longer works)|"
    r"(?:expires?|runs out|ends)\b[^.!?]*\bminutes?)\b",
    re.IGNORECASE,
)


def urgency_evidenced(excerpt):
    if excerpt.rstrip().endswith('?'):
        return False
    clauses = re.split(r'[,;]|\b(?:but|although|however)\b', excerpt, flags=re.IGNORECASE)
    return any(_URGENCY_CUE.search(clause) and not _UNREPORTED.search(clause) for clause in clauses)


def working_temporary_alternative(excerpt):
    return (8 <= len(excerpt) <= 300 and not excerpt.endswith('?') and _TEMPORARY_WORK.search(excerpt)
            and not _WORKAROUND_LIMIT.search(excerpt))


class PrioritySignal(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    level: Literal['high', 'medium', 'low']
    ticket_excerpt: str = Field(min_length=8, max_length=300)


class PrioritySignals(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    impact: PrioritySignal | None
    urgency: PrioritySignal | None


def priority(impact, urgency):
    if impact not in LEVELS or urgency not in LEVELS:
        return None
    matrix = {'high': ['P1', 'P2', 'P3'], 'medium': ['P2', 'P3', 'P4'], 'low': ['P3', 'P4', 'P4']}
    return matrix[impact][LEVELS.index(urgency)]


def assess_priority(ticket, signals=None):
    """Confirmed context takes precedence; model signals require exact incident excerpts.

    A retrieved incident's severity is never copied onto a new incident. The model
    interprets current facts with retrieved context; the server applies the matrix.
    """
    ticket = clean(ticket)
    values, sources, excerpts, questions = {}, {}, {}, []
    for field in QUESTIONS:
        value = ticket.get(field)
        source, excerpt = None, None
        if value in LEVELS:
            source = 'confirmed_context'
        else:
            value = None
            signal = (signals or {}).get(field)
            if signal:
                try:
                    parsed = PrioritySignal.model_validate(signal)
                except (ValueError, TypeError):
                    parsed = None
                if (parsed and ticket_has_excerpt(ticket, parsed.ticket_excerpt)
                        and (field != 'urgency' or urgency_evidenced(parsed.ticket_excerpt))):
                    value, excerpt, source = parsed.level, parsed.ticket_excerpt, 'rag_suggestion'
            if field == 'urgency' and (value is None or (value == 'high' and working_temporary_alternative(excerpt))):
                # shortcut: use explicit current workarounds; defer when timing or availability conflicts.
                facts = ticket_facts(ticket)
                if any(_URGENT_CONFLICT.search(fact) for fact in facts):
                    value, excerpt, source = None, None, None
                else:
                    workaround = next((fact for fact in facts if working_temporary_alternative(fact)), None)
                    if workaround:
                        value, excerpt, source = 'medium', workaround, 'ticket_evidence'
        if value is None:
            questions.append(QUESTIONS[field])
        values[field], sources[field], excerpts[field] = value, source, excerpt
    selected = priority(values['impact'], values['urgency'])
    suggested = any(source in ('rag_suggestion', 'ticket_evidence') for source in sources.values())
    status = (
        'needs_information'
        if selected is None
        else 'suggested'
        if suggested
        else 'confirmed_context'
    )
    basis = (
        'More incident facts are needed to suggest priority.'
        if selected is None
        else f'{selected} from {values["impact"]} impact and {values["urgency"]} urgency. '
        + (
            'Review the suggested levels before assigning priority.'
            if suggested
            else 'Uses confirmed incident context.'
        )
    )
    return {
        'priority': selected,
        'impact': values['impact'],
        'urgency': values['urgency'],
        'status': status,
        'requires_review': selected is None or suggested,
        'sources': sources,
        'excerpts': excerpts,
        'basis': basis,
        'missing_information': questions,
    }
