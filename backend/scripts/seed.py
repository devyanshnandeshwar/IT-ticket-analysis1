"""Stage a complete versioned synthetic corpus and activate it atomically.

This command writes a database. It is never invoked by training or evaluation.
--embed opts into API charges; a corpus pins its embedding model/dimensions.
"""
import argparse
import json
import os

import psycopg
from psycopg.types.json import Jsonb

from backend.ticket_api.privacy import clean
from backend.ticket_api.storage import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, corpus_fingerprint, demo_sources, validate_embedding


def seed(url, embed=False):
    sources = clean(demo_sources())
    version = corpus_fingerprint(sources)
    if not sources or len({s['id'] for s in sources}) != len(sources):
        raise ValueError('A corpus must be nonempty and have unique source IDs')
    provider = None
    if embed:
        from backend.ticket_api.provider import OpenAIProvider
        os.environ['ENABLE_EMBEDDINGS'] = 'true'
        provider = OpenAIProvider()
    # Embedding calls finish before the transaction; a failure never activates a partial corpus.
    entries = []
    for source in sources:
        vector = provider.embed(source['title']+' '+source['text']) if provider else None
        validate_embedding(vector)
        entries.append((source,vector))
    with psycopg.connect(url) as connection:
        connection.execute('SELECT pg_advisory_xact_lock(7214891002)')
        connection.execute('INSERT INTO evidence_corpora(version,source_count,embedding_model,embedding_dimensions) VALUES (%s,%s,%s,%s) ON CONFLICT(version) DO NOTHING',
                           (version,len(sources),EMBEDDING_MODEL,EMBEDDING_DIMENSIONS))
        for source,vector in entries:
            connection.execute('''INSERT INTO evidence_sources(corpus_version,id,payload,embedding,embedding_model)
                VALUES (%s,%s,%s,%s::vector,%s) ON CONFLICT(corpus_version,id) DO UPDATE SET
                embedding=COALESCE(EXCLUDED.embedding,evidence_sources.embedding),
                embedding_model=COALESCE(EXCLUDED.embedding_model,evidence_sources.embedding_model)''',
                (version,source['id'],Jsonb(source),json.dumps(vector) if vector is not None else None,
                 EMBEDDING_MODEL if vector is not None else None))
        count = connection.execute('SELECT count(*) FROM evidence_sources WHERE corpus_version=%s',(version,)).fetchone()[0]
        if count != len(sources):
            raise ValueError('Incomplete corpus; activation refused')
        connection.execute('INSERT INTO active_evidence_corpus(singleton,version) VALUES (true,%s) ON CONFLICT(singleton) DO UPDATE SET version=EXCLUDED.version',(version,))
    print(f'Activated {version}: {len(sources)} synthetic sources; embeddings={embed}')
    return version


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--embed', action='store_true')
    args = parser.parse_args()
    seed(os.environ['DATABASE_URL'],args.embed)
