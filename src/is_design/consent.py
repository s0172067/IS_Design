"""F2: контроль согласия и журнал событий.

Агент получает доступ к данным подключения только при действующем согласии
владельца (состояния: запрошено, действует, истекло, отозвано).
Каждое решение о доступе записывается в журнал.

Хранилища (память или PostgreSQL) подставляются через интерфейсы
ConsentStore и AuditSink; логика согласия от хранилища не зависит.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


class ConsentError(PermissionError):
    """Доступ запрещен: нет действующего согласия."""


@dataclass(frozen=True)
class AuditEvent:
    occurred_at: datetime
    actor: str
    action: str
    entity_name: str
    entity_id: int | None
    details: dict[str, Any] = field(default_factory=dict)


class AuditSink(Protocol):
    def record(self, occurred_at: datetime, actor: str, action: str, entity_name: str,
               entity_id: int | None = None, **details: Any) -> AuditEvent: ...


class AuditLog:
    """Журнал только для добавления (append-only) в памяти."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    def record(self, occurred_at: datetime, actor: str, action: str, entity_name: str,
               entity_id: int | None = None, **details: Any) -> AuditEvent:
        event = AuditEvent(occurred_at, actor, action, entity_name, entity_id, dict(details))
        self._events.append(event)
        return event

    @property
    def events(self) -> tuple[AuditEvent, ...]:
        return tuple(self._events)


@dataclass
class Consent:
    id: int
    connection: str
    agent: str
    scope: str
    requested_at: datetime
    granted_by: str | None = None
    granted_at: datetime | None = None
    expires_at: datetime | None = None
    revoked_at: datetime | None = None

    def state(self, now: datetime) -> str:
        if self.granted_at is None:
            return "запрошено"
        if self.revoked_at is not None:
            return "отозвано"
        if self.expires_at is not None and now >= self.expires_at:
            return "истекло"
        return "действует"


class ConsentStore(Protocol):
    def new(self, connection: str, agent: str, scope: str, now: datetime) -> Consent: ...
    def get(self, consent_id: int) -> Consent: ...
    def update(self, consent: Consent) -> None: ...
    def all(self) -> list[Consent]: ...


class MemoryConsentStore:
    def __init__(self) -> None:
        self._items: dict[int, Consent] = {}
        self._next_id = 1

    def new(self, connection: str, agent: str, scope: str, now: datetime) -> Consent:
        consent = Consent(self._next_id, connection, agent, scope, now)
        self._items[consent.id] = consent
        self._next_id += 1
        return consent

    def get(self, consent_id: int) -> Consent:
        return self._items[consent_id]

    def update(self, consent: Consent) -> None:
        self._items[consent.id] = consent

    def all(self) -> list[Consent]:
        return list(self._items.values())


class ConsentGate:
    def __init__(self, audit: AuditSink, store: ConsentStore | None = None) -> None:
        self._audit = audit
        self._store = store or MemoryConsentStore()

    def request(self, connection: str, agent: str, scope: str, now: datetime) -> Consent:
        consent = self._store.new(connection, agent, scope, now)
        self._audit.record(now, agent, "consent_requested", "consent", consent.id,
                           connection=connection, scope=scope)
        return consent

    def grant(self, consent_id: int, granted_by: str, expires_at: datetime, now: datetime) -> Consent:
        consent = self._store.get(consent_id)
        if consent.granted_at is not None:
            raise ValueError("consent already granted")
        if expires_at <= now:
            raise ValueError("expiry must be in the future")
        consent.granted_by = granted_by
        consent.granted_at = now
        consent.expires_at = expires_at
        self._store.update(consent)
        self._audit.record(now, granted_by, "consent_granted", "consent", consent_id,
                           expires_at=expires_at.isoformat())
        return consent

    def revoke(self, consent_id: int, revoked_by: str, now: datetime) -> Consent:
        consent = self._store.get(consent_id)
        consent.revoked_at = now
        self._store.update(consent)
        self._audit.record(now, revoked_by, "consent_revoked", "consent", consent_id)
        return consent

    def check(self, connection: str, agent: str, scope: str, now: datetime) -> Consent:
        """Возвращает действующее согласие или выбрасывает ConsentError."""
        for consent in self._store.all():
            if (consent.connection == connection and consent.agent == agent
                    and consent.scope == scope and consent.state(now) == "действует"):
                self._audit.record(now, agent, "access_allowed", "consent", consent.id,
                                   connection=connection, scope=scope)
                return consent
        self._audit.record(now, agent, "access_denied", "connection", None,
                           connection=connection, scope=scope)
        raise ConsentError(f"нет действующего согласия: {agent} → {connection} ({scope})")

    def get(self, consent_id: int) -> Consent:
        return self._store.get(consent_id)
