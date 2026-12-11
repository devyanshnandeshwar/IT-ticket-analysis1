"""The prediction-time feature contract shared by training and serving."""
import re
import unicodedata

FEATURE_VERSION = 'intake-title-description-v1'


def intake_text(row):
    # Deliberately exclude assignment, labels, appended symptoms and all outcomes.
    return ' '.join(unicodedata.normalize('NFKC', str(row.get(k, ''))).strip()
                    for k in ('title', 'description')).strip()


def intake_tokens(text):
    # Keep negation and complete error codes; no learned transform or stopword removal.
    return re.findall(r'(?u)\b[\w]+(?:[-.][\w]+)*\b', unicodedata.normalize('NFKC', text).casefold())
