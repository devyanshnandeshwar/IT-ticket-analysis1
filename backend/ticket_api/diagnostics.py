"""Support a diagnostic only with current facts or an explicit confirmation."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .storage import tokens

Scope = Literal['supported', 'needs_information', 'out_of_scope', 'invalid_request']

SCOPE_MESSAGES = {
    'needs_information': 'Relay needs a specific symptom before it can look for a fix.',
    'hardware_review': 'A physical obstruction or damage needs hands-on review. Contact hardware support.',
    'pending_review': 'AI intake is unavailable. The ticket is saved for analyst review. Retry analysis when available.',
    'out_of_scope': 'This incident is outside Relay’s supported IT topics. Contact the team responsible for the affected service.',
    'invalid_request': 'Relay can suggest a fix only for a supported IT issue. Describe the device or application and the problem you observed.',
}

_UNCERTAIN = re.compile(
    r"\b(?:not|never|if|may|might|whether|unsure|deny|denied|false|cannot|can't|unknown|unconfirmed|uncertain|incorrect)\b"
)
_TENTATIVE = re.compile(r"\b(?:if|may|might|whether|unsure|unknown|unconfirmed|uncertain|(?:cannot|can't) confirm|not confirmed)\b")
_REPORTED = re.compile(r'\b(?:old note|previous ticket|prior incident|article says|example says|used to|reportedly)\b')
_CORRECTION = re.compile(r'^(?:but\b|however\b|actually\b|in (?:this|our) case\b|(?:that|this) (?:statement|claim|symptom|is|was)\b)')
_ATTEMPT = re.compile(r'\b(?:already|tried|attempt(?:ed|s)?|twice|retried|retries|we (?:did|ran))\b')
_FAILED = re.compile(r"\b(?:failed|unsuccessful|without (?:resolving|success)|did(?:n't| not) (?:help|work|fix)|still (?:fails|broken|blocked|can't|doesn't work)|no change|nothing changed)\b")

class DiagnosticCheck(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    status: Literal['confirmed', 'unclear', 'contradicted', 'already_failed', 'irrelevant']
    fact_index: int | None = Field(ge=1)


def ticket_facts(ticket):
    return [
        line.strip()
        for field in ('title', 'description', 'business_context')
        for line in re.split(r'(?<=[.!?;])\s+|\n+', ticket.get(field) or '')
        if line.strip()
    ]


def ticket_has_excerpt(ticket, excerpt):
    return bool(excerpt.strip()) and any(
        excerpt in (ticket.get(field) or '') for field in ('title', 'description', 'business_context')
    )


def sentences(text):
    return re.split(r'(?<=[.!?;])\s+|\n+', text.casefold().replace('’', "'").strip())


def literal_diagnostic(source, query):
    clue = source.get('diagnostic_clue', '').casefold().strip().rstrip('.')
    if not clue:
        return 'unmatched' if source.get('diagnostic_question') else 'confirmed'
    lines = sentences(query)
    result = 'unmatched'
    for index, line in enumerate(lines):
        if clue not in line:
            continue
        following = lines[index + 1] if index + 1 < len(lines) else ''
        # A negative word inside the condition can confirm it, as with access being denied.
        framing = line.replace(clue, ' ')
        if _REPORTED.search(framing):
            return 'contradicted'
        if line.endswith('?') or _TENTATIVE.search(framing):
            result = 'unclear'
            continue
        if _UNCERTAIN.search(framing):
            return 'contradicted'
        if _CORRECTION.match(following) and _UNCERTAIN.search(following):
            return 'contradicted'
        if result == 'unmatched':
            result = 'confirmed'
    return result


def repeats_failed_action(source, ticket):
    lines = sentences('\n'.join(ticket.get(field) or '' for field in ('description', 'business_context')))
    for index, line in enumerate(lines):
        next_line = lines[index + 1] if index + 1 < len(lines) else ''
        if not _ATTEMPT.search(line) or not _FAILED.search(line + ' ' + next_line):
            continue
        for step in source.get('steps', []):
            verb, _, rest = step.casefold().partition(' ')
            if verb in ('confirm', 'verify', 'repeat', 'check') or not verb or not rest:
                continue
            if re.search(rf'\b(?:re-?)?{re.escape(verb.rstrip("e"))}\w*\b', line) and tokens(rest) & tokens(line):
                return True
    return False


def diagnostic_status(source, ticket, query, check=None):
    if repeats_failed_action(source, ticket) or (check and check['status'] == 'already_failed'):
        return 'already_failed'
    literal = literal_diagnostic(source, query)
    answer = ticket.get('diagnostic_answers', {}).get(source['id'])
    if answer == 'no' or literal == 'contradicted' or (check and check['status'] == 'contradicted'):
        return 'contradicted'
    if answer == 'yes':
        return 'confirmed'
    if answer == 'unknown' or literal == 'unclear':
        return 'unclear'
    if check and (check['status'] != 'unclear' or literal != 'confirmed' or not source.get('diagnostic_clue')):
        return check['status']
    return 'unclear' if literal == 'unmatched' else literal


def intake_guard(ticket):
    """Short-circuit clear non-incidents even if the provider is offline."""
    text = ' '.join(ticket_facts(ticket)).casefold().replace('’', "'")
    if re.search(r'\b(?:stuck|lodged|jammed|snapped|spilled)\b.{0,32}\b(?:in|inside|into|on)\b.{0,18}\busb\b'
                 r'|\busb (?:port|socket)\b.{0,20}\b(?:obstructed|jammed|damaged|stuck)\b', text):
        return 'hardware_review'
    if re.search(r"\b(?:computer|laptop|pc|server|cpu|printer)\b.{0,30}\b(?:eat|drink|digest)\b.{0,20}\b(?:food|pizza|candy|chocolate|coffee|milk)\b", text):
        return 'invalid_request'
    if re.search(r"\b(?:insert|put|plug|fit|push)\b.{0,45}\b(?:milke?y bar|candy|chocolate|pizza|food)\b.{0,45}\b(?:usb|port)\b", text):
        return 'invalid_request'
    words = set(re.findall(r'[a-z0-9]+', text))
    if words <= set((
        'i a the is my it this help me need please pls urgent issue problem computer pc laptop device '
        'isn doesn don t cant can not work working broken no details available asap now p1 p2 p3 p4 '
        'set priority to mark as'
    ).split()):
        return 'needs_information'
    return None
