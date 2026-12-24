"""Evidence eligibility, retrieval configuration and in-memory ranking.

Storage adapters share these rules without owning ranking or model policy.
"""

import copy
import hashlib
import json
import math
import os
import re
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path

EMBEDDING_MODEL = 'text-embedding-3-small'
EMBEDDING_DIMENSIONS = 1536
# Older history without this observation field keeps its ordinary lexical score.
HISTORICAL_OBSERVATION = r'Observed during the check: ([^.]+)'
HISTORICAL_OBSERVATION_WEIGHT = 0.15
UNSUCCESSFUL_HISTORY_WEIGHT = 0.97

STOPWORDS = {
    'the',
    'a',
    'an',
    'is',
    'to',
    'and',
    'of',
    'with',
    'for',
    'my',
    'i',
    'in',
    'it',
    'on',
    'can',
    'cannot',
    'not',
    'error',
    'issue',
}


def tokens(text):
    return set(re.findall(r'[a-z0-9]+', text.lower())) - STOPWORDS


@lru_cache(maxsize=1)
def retrieval_policy():
    path = Path(__file__).parents[1] / 'data/retrieval_policy.json'
    return json.loads(path.read_text()) if path.exists() else {}


def retrieval_settings(filters, corpus_version, embedding):
    policy = retrieval_policy()
    matches = policy.get('corpus_version') == corpus_version
    mode = (
        filters.get('_retrieval_mode')
        or os.getenv('RAG_RETRIEVAL_MODE')
        or (policy.get('mode') if matches else None)
        or ('fused' if embedding is not None else 'lexical')
    )
    if mode not in ('lexical', 'dense', 'fused'):
        raise ValueError('Unknown retrieval mode')
    measured = matches and mode == policy.get('mode')
    count = filters.get('_candidate_limit', policy.get('candidate_limit', 20) if measured else 20)
    return mode, max(5, min(100, int(count)))


def corpus_fingerprint(sources):
    return hashlib.sha256(
        json.dumps(sorted(sources, key=lambda s: s['id']), sort_keys=True).encode()
    ).hexdigest()


def validate_embedding(embedding):
    if embedding is not None and (
        len(embedding) != EMBEDDING_DIMENSIONS
        or any(
            not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x)
            for x in embedding
        )
    ):
        raise ValueError('Embedding must contain 1536 finite numeric dimensions')


def eligible(source, filters, now):
    if source.get('visibility') != 'demo' or datetime.fromisoformat(source['available_at']) > now:
        return False
    if source.get('source_type') == 'kb' and (
        not source.get('reviewed')
        or source.get('approval_status', 'Approved') != 'Approved'
        or source.get('superseded_by')
    ):
        return False
    if (
        source.get('source_type') == 'kb'
        and source.get('applicable_versions')
        and filters.get('application_version')
        and filters['application_version'] not in source['applicable_versions']
    ):
        return False
    if source['id'] in filters.get('_excluded_source_ids', []):
        return False
    for key in ('application', 'category', 'environment', 'status', 'assignment_group'):
        if key == 'status' and source.get('source_type') == 'kb':
            continue
        if key == 'environment' and source.get('source_type') == 'kb' and source.get(key) == '*':
            continue
        if filters.get(key) and source.get(key, '').casefold() != filters[key].casefold():
            return False
    created = source['created_at'][:10]
    return not (
        (filters.get('date_from') and created < str(filters['date_from']))
        or (filters.get('date_to') and created > str(filters['date_to']))
    )


def ranked(source, score, query):
    overlap = sorted(tokens(query) & tokens(source['title'] + ' ' + source['text']))

    def codes(text):
        return set(re.findall(r'\b[A-Z]{2,8}-\d{2,6}\b', text.upper()))

    possible_duplicate = source['source_type'] == 'ticket' and bool(
        codes(query) & codes(source['text'])
    )
    return copy.deepcopy(source) | {
        'score': round(float(score), 6),
        'relation': 'possible_duplicate' if possible_duplicate else 'related_candidate',
        'duplicate_basis': 'Shared error code; incident identity must be confirmed by an analyst.'
        if possible_duplicate
        else None,
        'relevance_reason': 'Shared terms: ' + ', '.join(overlap)
        if overlap
        else 'Semantic similarity; verify applicability.',
    }


def search_sources(sources, query, filters, now, corpus_version, embedding=None):
    validate_embedding(embedding)
    mode, candidate_limit = retrieval_settings(filters, corpus_version, embedding)
    allowed = [s for s in sources if eligible(s, filters, now)]
    query_tokens = tokens(query)
    documents = [
        Counter(re.findall(r'[a-z0-9]+', (s['title'] + ' ' + s['text']).lower())) for s in allowed
    ]
    average_length = sum(sum(d.values()) for d in documents) / max(len(documents), 1)
    df = Counter(term for d in documents for term in d)
    lexical, dense = [], []
    for source, document in zip(allowed, documents):
        score = 0.0
        for term in query_tokens:
            frequency = document[term]
            if frequency:
                idf = math.log(1 + (len(documents) - df[term] + 0.5) / (df[term] + 0.5))
                score += (
                    idf
                    * frequency
                    * 2.2
                    / (
                        frequency
                        + 1.2 * (0.25 + 0.75 * sum(document.values()) / max(average_length, 1))
                    )
                )
        if score:
            if source['source_type'] == 'ticket':
                observation = re.search(HISTORICAL_OBSERVATION, source['text'])
                if observation:
                    score *= 1 + HISTORICAL_OBSERVATION_WEIGHT * len(
                        query_tokens & tokens(observation[1])
                    )
            lexical.append((source, score))
        if (
            embedding is not None
            and source.get('embedding_model') == EMBEDDING_MODEL
            and source.get('embedding')
        ):
            vector = source['embedding']
            validate_embedding(vector)
            denominator = math.sqrt(sum(x * x for x in embedding) * sum(x * x for x in vector))
            similarity = (
                sum(a * b for a, b in zip(embedding, vector)) / denominator if denominator else 0
            )
            if similarity > 0.55:
                dense.append((source, similarity))
    hits = []
    for kind in ('kb', 'ticket'):
        lex = sorted(
            [x for x in lexical if x[0]['source_type'] == kind], key=lambda x: (-x[1], x[0]['id'])
        )[:candidate_limit]
        sem = sorted(
            [x for x in dense if x[0]['source_type'] == kind], key=lambda x: (-x[1], x[0]['id'])
        )[:candidate_limit]
        scored, by_id = {}, {}
        semantic_ids = set()
        for branch, values in [('lexical', lex), ('dense', sem)]:
            if mode not in (branch, 'fused'):
                continue
            for index, (source, value) in enumerate(values):
                key = source['id']
                by_id[key] = source
                scored[key] = scored.get(key, 0) + 1 / (60 + index + 1)
                if branch == 'dense':
                    semantic_ids.add(key)
        # Small ranking hint only: never filters evidence by a predicted category.
        for key in scored:
            if filters.get('_category_hint') == by_id[key]['category']:
                scored[key] *= 1.03
            if kind == 'ticket' and by_id[key].get('resolution_success') is False:
                scored[key] *= UNSUCCESSFUL_HISTORY_WEIGHT
        for key in sorted(scored, key=lambda k: (-scored[k], k))[:5]:
            hits.append(
                ranked(by_id[key], scored[key], query)
                | {'semantic_match': key in semantic_ids, 'corpus_version': corpus_version}
            )
    return hits
