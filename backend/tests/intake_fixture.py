"""Deterministic provider for retrieval tests and the browser's disposable API."""
from backend.ticket_api.diagnostics import DiagnosticCheck


class Provider:
    classification_enabled = True
    classification_model = 'test-model'
    classification_daily_tokens = 1000

    def __init__(self, **changes):
        self.calls = 0
        self.checks = changes.pop('diagnostic_checks', {})
        self.changes = changes

    def classify(self, ticket, evidence, taxonomy, reserve, release=None):
        self.calls += 1
        return dict(category='Network', subcategory='VPN', confidence=0.99, scope='supported',
                    evidence_ids=[], ticket_excerpt=ticket['description'][:80], needs_clarification=False,
                    missing_information=[], explanation='Ticket explicitly concerns VPN access.',
                    model='fake', usage={'input_tokens': 10, 'output_tokens': 5}) | self.changes

    def diagnose(self, ticket, sources, reserve, release):
        return {h['id']: DiagnosticCheck.model_validate(self.checks[h['id']])
                for h in sources if h['id'] in self.checks}, {}


def browser_app():
    from backend.ticket_api.main import create_app
    from backend.ticket_api.storage import MemoryStore

    class BrowserProvider(Provider):
        def classify(self, ticket, evidence, taxonomy, reserve, release=None):
            from datetime import datetime, timezone
            reserve(datetime.now(timezone.utc).date().isoformat(), 100, self.classification_daily_tokens)
            return super().classify(ticket, evidence, taxonomy, reserve, release)

    return create_app(store=MemoryStore(), provider=BrowserProvider())
