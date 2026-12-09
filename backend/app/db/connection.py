"""Lazy PostgreSQL engine; tests may override the session dependency."""
import os
from collections.abc import Iterator
from functools import lru_cache

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.orm import Session


def database_url() -> URL:
    url = make_url(os.environ['RESEARCHMIND_DATABASE_URL'])
    if url.drivername == 'postgresql':
        url = url.set(drivername='postgresql+psycopg')
    if url.drivername != 'postgresql+psycopg':
        raise ValueError('PostgreSQL with psycopg is required')
    return url


@lru_cache(maxsize=1)
def engine() -> Engine:
    url = database_url()
    return create_engine(
        url, pool_pre_ping=True, pool_size=5, max_overflow=5, pool_timeout=5,
        connect_args={'connect_timeout': 5},
    )


def database() -> Iterator[Session]:
    try:
        bind = engine()
    except (KeyError, ValueError, ImportError):
        raise HTTPException(503, 'Database unavailable') from None
    with Session(bind, expire_on_commit=False) as db:
        try:
            yield db
        finally:
            db.rollback()
