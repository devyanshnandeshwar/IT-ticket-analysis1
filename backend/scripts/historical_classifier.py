"""Historical offline classification benchmark."""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from backend.ticket_api.baseline import TextBaseline
from backend.ticket_api.classification import _review
from backend.ticket_api.features import intake_text
from backend.ticket_api.privacy import clean
from backend.ticket_api.taxonomy import DATA, digest, load_taxonomy, valid_label

VERSION = 'hybrid-classification-v1'


class HybridClassifier:
    """Historical benchmark only. Never instantiated by the API."""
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
            from backend.ticket_api.frozen_classifier import FrozenClassifier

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

    def classify(self, ticket, hits, cutoff, provider=None):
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
            and ticket.get('impact') and ticket.get('urgency')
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
        return _review(ticket, sources, self.store, provider, result, reason)
