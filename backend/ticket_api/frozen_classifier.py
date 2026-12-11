"""Read a frozen local classifier once; prediction never trains a model."""

import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from .baseline import TextBaseline
from .features import FEATURE_VERSION, intake_text
from .privacy import clean
from .taxonomy import load_taxonomy


class FrozenClassifier:
    def __init__(self, path):
        path = Path(path)
        raw = path.read_bytes()
        self.sha256 = hashlib.sha256(raw).hexdigest()
        if path.suffix == '.json':
            bundle = json.loads(raw)
            data = bundle['model']
            self.model = TextBaseline()
            self.model.documents = Counter(
                {(r['category'], r['subcategory']): r['documents'] for r in data['classes']}
            )
            self.model.words = {
                (r['category'], r['subcategory']): Counter(r['words']) for r in data['classes']
            }
            self.model.vocabulary = set(data['vocabulary'])
            self.metadata = {k: v for k, v in bundle.items() if k != 'model'}
        else:
            # Only operator-configured, locally trained bundles are trusted. A checksum
            # detects corruption; it does not make an untrusted pickle safe to load.
            expected = path.with_suffix('.sha256').read_text().strip()
            if expected != self.sha256:
                raise ValueError('Classifier artifact checksum mismatch')
            import joblib
            import sklearn

            bundle = joblib.load(path)
            self.model, self.metadata = bundle['model'], bundle['metadata']
            if self.metadata.get('sklearn') != sklearn.__version__:
                raise ValueError('Classifier scikit-learn version mismatch')
        if self.metadata.get('version') != 'classifier-artifact-v1':
            raise ValueError('Unsupported classifier artifact version')
        if self.metadata.get('feature_version') != FEATURE_VERSION:
            raise ValueError('Classifier feature contract mismatch')
        if self.metadata['taxonomy'] != load_taxonomy():
            raise ValueError('Classifier taxonomy mismatch')
        self.parents = {
            r['subcategory']: r['category'] for r in self.metadata['taxonomy']['labels']
        }

    def unavailable(self, reason: str | None = None):
        result = {
            'scores': [],
            'training_sha256': self.sha256,
            'training_rows': self.metadata['training_rows'],
            'frozen': True,
            'model_name': self.metadata['model_name'],
            'automatic_accepted': False,
            'calibrated': False,
        }
        if reason is not None:
            result['unavailable_reason'] = reason
        return result

    def predict(self, ticket, cutoff):
        metadata = self.metadata
        result = self.unavailable()
        if datetime.fromisoformat(metadata['training_available_at']) > cutoff:
            return result | {'unavailable_reason': 'frozen_model_postdates_intake'}
        text = clean(intake_text(ticket))
        if not text:
            return result
        if isinstance(self.model, TextBaseline):
            result['scores'] = self.model.predict_scores(text)
        elif hasattr(self.model, 'predict_proba'):
            # An OOV or whitespace input must not acquire high confidence from a prior.
            estimator = (
                self.model.calibrated_classifiers_[0].estimator
                if hasattr(self.model, 'calibrated_classifiers_')
                else self.model
            )
            if not estimator.named_steps['features'].transform([text]).nnz:
                return result
            probabilities = self.model.predict_proba([text])[0]
            result['scores'] = sorted(
                [
                    dict(
                        category=self.parents[str(label)],
                        subcategory=str(label),
                        probability=float(value),
                    )
                    for label, value in zip(self.model.classes_, probabilities)
                ],
                key=lambda r: -r['probability'],
            )
        else:
            # Uncalibrated SVM artifacts are offline experiments, not probability servers.
            return result | {'unavailable_reason': 'model_has_no_calibrated_probabilities'}
        calibration_ready = (
            not metadata.get('promotion_blocked')
            and metadata.get('selected_model')
            and metadata['selected_model']['kind'] == metadata['model_name']
            and metadata.get('calibration_available_at')
            and datetime.fromisoformat(metadata['calibration_available_at']) <= cutoff
        )
        result['calibrated'] = bool(calibration_ready)
        threshold = metadata['acceptance_policy'].get('threshold')
        result['automatic_accepted'] = bool(
            calibration_ready
            and threshold is not None
            and result['scores']
            and result['scores'][0]['probability'] >= threshold
        )
        return result
