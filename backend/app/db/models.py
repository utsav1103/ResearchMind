"""Initial identity and workspace schema; later migrations extend it."""
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = 'users'
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(512))
    role: Mapped[str] = mapped_column(String(16), default='user')
    status: Mapped[str] = mapped_column(String(16), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        CheckConstraint("role in ('user','admin')", name='ck_user_role'),
        CheckConstraint("status in ('active','disabled')", name='ck_user_status'),
        CheckConstraint('email = lower(email)', name='ck_user_email_lower'),
    )


class Session(Base):
    __tablename__ = 'sessions'
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC)+timedelta(hours=24))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Workspace(Base):
    __tablename__ = 'workspaces'
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), index=True)
    name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(16), default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (CheckConstraint("status in ('active','deleting')", name='ck_workspace_status'),)


class Membership(Base):
    __tablename__ = 'memberships'
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey('workspaces.id', ondelete='CASCADE'), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(16))
    __table_args__ = (CheckConstraint("role in ('owner','editor','viewer')", name='ck_membership_role'),)


class Document(Base):
    __tablename__ = 'documents'
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey('workspaces.id', ondelete='CASCADE'), index=True)
    title: Mapped[str] = mapped_column(String(500))
    paper_id: Mapped[UUID | None] = mapped_column(ForeignKey("papers.id", ondelete="RESTRICT", name="fk_documents_paper"))
    active_version: Mapped[int] = mapped_column(Integer, server_default="1")
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    parser_version: Mapped[str | None] = mapped_column(String(120))
    embedding_version: Mapped[str | None] = mapped_column(String(120))
    content_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default='active')
    __table_args__ = (
        UniqueConstraint('workspace_id', 'id'),
        UniqueConstraint('workspace_id', 'content_hash'),
        CheckConstraint("status in ('active','deleting')", name='ck_document_status'),
        CheckConstraint("active_version > 0", name="ck_document_version"),
        CheckConstraint("size_bytes IS NULL OR size_bytes > 0", name="ck_document_size"),
    )


class DocumentGrant(Base):
    __tablename__ = 'document_grants'
    workspace_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    document_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    __table_args__ = (
        ForeignKeyConstraint(['workspace_id', 'document_id'], ['documents.workspace_id', 'documents.id'], ondelete='CASCADE'),
        ForeignKeyConstraint(['workspace_id', 'user_id'], ['memberships.workspace_id', 'memberships.user_id'], ondelete='CASCADE'),
    )


class OutboxEvent(Base):
    __tablename__ = 'outbox_events'
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[UUID] = mapped_column(Uuid)
    workspace_id: Mapped[UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    state: Mapped[str] = mapped_column(String(16), server_default="pending")
    last_error: Mapped[str | None] = mapped_column(String(64))
    __table_args__ = (
        UniqueConstraint('kind', 'target_id'),
        CheckConstraint("kind IN ('delete_workspace','delete_account','delete_document')", name="ck_outbox_kind"),
        CheckConstraint("(kind = 'delete_document' AND workspace_id IS NOT NULL) OR (kind <> 'delete_document' AND workspace_id IS NULL)", name="ck_outbox_scope"),
        CheckConstraint("attempts >= 0", name="ck_outbox_attempts"),
        CheckConstraint("state IN ('pending','dead')", name="ck_outbox_state"),
        Index("ix_outbox_due", "state", "next_attempt_at", "created_at", "id"),
    )


class AuthRateWindow(Base):
    __tablename__ = 'auth_rate_windows'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    count: Mapped[int]
    __table_args__ = (CheckConstraint("count BETWEEN 1 AND 10", name="ck_auth_rate_count"),)

# Register research tables with the shared metadata.
from app.db import research_schema  # noqa: F401
