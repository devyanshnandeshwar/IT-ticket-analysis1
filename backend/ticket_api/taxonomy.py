"""Shared taxonomy validation without classifier or storage dependencies."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parents[1] / 'data'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


@lru_cache(maxsize=1)
def load_taxonomy():
    return json.loads((DATA / 'taxonomy.json').read_text())


def valid_label(category, subcategory):
    return any(
        r['category'] == category and r['subcategory'] == subcategory
        for r in load_taxonomy()['labels']
    )
