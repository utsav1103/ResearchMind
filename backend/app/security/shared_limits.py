"""Database-backed fixed-window admission control across API processes."""
from hashlib import sha256
from time import time

from fastapi import HTTPException, Request
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import AuthRateWindow


def admit_shared(db: Session, request: Request, action: str) -> None:
    # Separate transaction: failed authentication must not roll back the counter.
    bind = db.get_bind()
    if bind.dialect.name != 'postgresql':
        from app.security.limits import admit
        admit(request, action)
        return
    key = sha256(f'{action}:{request.client.host if request.client else "unknown"}'.encode()).hexdigest()
    window = int(time()) // 60
    rate = AuthRateWindow
    statement = insert(rate).values(key=key, window=window, count=1)
    upsert = statement.on_conflict_do_update(
        index_elements=[rate.key, rate.window],
        set_={'count': rate.count + 1},
        where=rate.count < 10,
    ).returning(rate.count)
    with Session(bind) as counter, counter.begin():
        count = counter.scalar(upsert)
        counter.execute(delete(rate).where(rate.window < window - 2))
    if count is None:
        raise HTTPException(429, 'Try again later', headers={'Retry-After': '60'})
