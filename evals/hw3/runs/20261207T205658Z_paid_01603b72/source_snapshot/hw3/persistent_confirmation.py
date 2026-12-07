from hw3.confirmation import ConfirmationGate
from hw3.note_authorization import PolicyError


class PersistentConfirmationGate(ConfirmationGate):
    def __init__(self, principal, campaign, signing_key, store, **kwargs):
        super().__init__(principal, [campaign], signing_key, **kwargs)
        self.campaign = campaign
        self.store = store

    def invalidate_all(self):
        """Trusted session reset/switch/expiry revokes even an exported authorization."""
        with self._lock:
            for operation_id, pending in self._pending.items():
                self.store.revoke(self.campaign, operation_id, self.principal)
                pending.state = 'denied'
                pending.preview_nonce = None

    def request(self, values):
        operation_id = super().request(values)
        with self.store.connection() as db:
            self.store.event(db, 'requested_call', operation_id, None, 'pending')
        return operation_id

    def update(self, operation_id, changes):
        with self._lock:
            pending = self._get(operation_id)
            if any(pending.values.get(k) != v for k, v in changes.items()):
                self.store.revoke(self.campaign, operation_id, self.principal)
            super().update(operation_id, changes)

    def cancel(self, operation_id):
        with self._lock:
            self.store.revoke(self.campaign, operation_id, self.principal)
            super().cancel(operation_id)

    def _terminal_decision(self, operation_id, nonce, command):
        with self._lock:
            approved = super()._terminal_decision(operation_id, nonce, command)
            if approved:
                status = self.authorization_status(self.principal, operation_id)
                if status is None:
                    raise PolicyError('EXPIRED')
                try:
                    self.store.grant(self.campaign, operation_id, self.principal, status)
                except Exception:
                    super().cancel(operation_id)
                    raise
            return approved
