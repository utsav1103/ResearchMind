"""Durable bounded cleanup polling. External purges must be idempotent and time-bounded."""
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import OutboxEvent
from app.services.deletion import process_account, process_document, process_workspace
from app.services.storage import LocalStorage

MAX_ATTEMPTS = 8


def cleanup_batch(factory: sessionmaker[Session], storage: LocalStorage,
                  purge_derived: Callable[[UUID], None], limit: int = 20,
                  *, purge_document: Callable[[UUID, UUID], None] | None = None,
                  clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> dict[str, int]:
    if not 1 <= limit <= 100:
        raise ValueError('Invalid batch size')
    kinds = ['delete_workspace', 'delete_account']
    if purge_document is not None:
        kinds.append('delete_document')
    def due():
        return (OutboxEvent.kind.in_(kinds),
                OutboxEvent.state == 'pending', OutboxEvent.next_attempt_at <= clock())
    counts = {'completed': 0, 'deferred': 0, 'failed': 0, 'dead': 0}
    seen: list[UUID] = []
    for _ in range(limit):
        with factory.begin() as db:
            # Claim one due event; skip busy rows rather than blocking the queue.
            intent = db.scalar(select(OutboxEvent).where(*due(), OutboxEvent.id.not_in(seen))
                               .order_by(OutboxEvent.next_attempt_at, OutboxEvent.created_at, OutboxEvent.id)
                               .limit(1).with_for_update(skip_locked=True))
            if intent is None:
                break
            seen.append(intent.id)
            try:
                with db.begin_nested():
                    if intent.kind == 'delete_workspace':
                        done = process_workspace(db, intent.target_id, storage, purge_derived)
                    elif intent.kind == 'delete_account':
                        done = process_account(db, intent.target_id)
                    else:
                        if purge_document is None or intent.workspace_id is None:
                            raise ValueError('Document purge unavailable')
                        done = process_document(db, intent.workspace_id, intent.target_id, storage, purge_document)
                if done:
                    counts['completed'] += 1
                else:
                    intent.next_attempt_at = clock() + timedelta(seconds=30)
                    counts['deferred'] += 1
            except Exception:  # noqa: BLE001 - persist failures from purge adapters.
                # Savepoint rollback retains the claim; never log exception contents.
                intent.attempts += 1
                intent.last_error = 'cleanup_failed'
                intent.next_attempt_at = clock() + timedelta(seconds=min(3600, 30 * 2 ** min(intent.attempts - 1, 7)))
                if intent.attempts >= MAX_ATTEMPTS:
                    intent.state = 'dead'
                    counts['dead'] += 1
                counts['failed'] += 1
    return counts


def requeue_dead(db: Session, event_id: UUID, *, now: datetime | None = None) -> bool:
    """Internal operator action after investigating failure; caller commits.

    This is not exposed as an HTTP endpoint and must never restore resource access.
    """
    intent = db.scalar(select(OutboxEvent).where(OutboxEvent.id == event_id,
        OutboxEvent.state == 'dead').with_for_update())
    if intent is None:
        return False
    intent.state = 'pending'
    intent.attempts = 0
    intent.last_error = None
    intent.next_attempt_at = now or datetime.now(UTC)
    return True
