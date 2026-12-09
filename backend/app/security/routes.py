"""Identity API with opaque cookies and origin-bound CSRF protection."""
import hmac
import os
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.connection import database
from app.db.models import Membership, User, Workspace
from app.db.models import Session as LoginSession
from app.security.authorization import workspace_role
from app.security.credentials import (
    hash_password,
    new_session_token,
    token_digest,
    verify_password,
)
from app.security.shared_limits import admit_shared

router = APIRouter(prefix='/api/v1')
DB = Annotated[Session, Depends(database)]
COOKIE = 'rm_session'
CSRF = 'rm_csrf'
_DUMMY_HASH = hash_password('dummy-not-a-user-password')


class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=256)


class WorkspaceInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)


def origin(request: Request) -> None:
    allowed = os.getenv('RESEARCHMIND_ORIGIN', 'http://localhost:5173')
    if request.headers.get('origin') != allowed:
        raise HTTPException(403, 'Origin rejected')


def session_token(request: Request) -> str:
    token = request.cookies.get(COOKIE, '')
    if not token or len(token) > 128:
        raise HTTPException(401, 'Authentication required')
    return token


SessionToken = Annotated[str, Depends(session_token)]


def identity(token: SessionToken, db: DB) -> tuple[User, LoginSession]:
    row = db.execute(select(User, LoginSession).join(LoginSession, LoginSession.user_id == User.id).where(
        LoginSession.token_hash == token_digest(token), LoginSession.revoked_at.is_(None),
        LoginSession.expires_at > datetime.now(UTC), LoginSession.absolute_expires_at > datetime.now(UTC), User.status == 'active')).first()
    if row is None:
        raise HTTPException(401, 'Authentication required')
    return row[0], row[1]


Identity = Annotated[tuple[User, LoginSession], Depends(identity)]


def mutation(request: Request, actor: Identity, token: SessionToken, db: DB) -> tuple[User, LoginSession]:
    origin(request)
    expected = token_digest('csrf:' + token)
    supplied = request.headers.get('x-csrf-token', '')
    if not supplied.isascii() or not hmac.compare_digest(expected, supplied):
        raise HTTPException(403, 'CSRF rejected')
    user = db.scalar(select(User).where(User.id == actor[0].id, User.status == 'active').with_for_update())
    if user is None:
        raise HTTPException(401, 'Authentication required')
    return identity(token, db)


Mutation = Annotated[tuple[User, LoginSession], Depends(mutation)]


def issue(db: Session, user: User, response: Response, absolute: datetime | None = None) -> None:
    now = datetime.now(UTC)
    absolute = absolute or now + timedelta(hours=24)
    if absolute.tzinfo is None:
        absolute = absolute.replace(tzinfo=UTC)
    expires = min(now + timedelta(hours=8), absolute)
    if expires <= now:
        raise HTTPException(401, "Session unavailable")
    token, digest = new_session_token()
    db.add(LoginSession(user_id=user.id, token_hash=digest, expires_at=expires, absolute_expires_at=absolute))
    db.commit()
    secure = os.getenv('RESEARCHMIND_ENV') == 'production'
    response.set_cookie(COOKIE, token, httponly=True, secure=secure, samesite='lax', max_age=int((expires-now).total_seconds()))
    response.set_cookie(CSRF, token_digest('csrf:' + token), secure=secure, samesite='lax', max_age=int((expires-now).total_seconds()))


def profile(user: User) -> dict[str, str]:
    return {'id': str(user.id), 'email': user.email, 'role': user.role, 'display_name': user.display_name or ''}


@router.post('/auth/register', status_code=201, dependencies=[Depends(origin)])
def register(body: Credentials, db: DB, request: Request) -> dict[str, str]:
    admit_shared(db, request, 'register')
    email = body.email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise HTTPException(422, 'Invalid email')
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Registration unavailable') from None
    return profile(user)


@router.post('/auth/login', dependencies=[Depends(origin)])
def login(body: Credentials, db: DB, response: Response, request: Request) -> dict[str, str]:
    admit_shared(db, request, 'login')
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    valid = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not valid or user.status != 'active':
        raise HTTPException(401, 'Invalid credentials')
    # Serialize issuance with account disablement, re-read after password hashing.
    verified_hash = user.password_hash
    user = db.scalar(select(User).where(User.id == user.id, User.status == 'active')
                     .with_for_update().execution_options(populate_existing=True))
    if user is None or user.password_hash != verified_hash:
        raise HTTPException(401, 'Invalid credentials')
    issue(db, user, response)
    return profile(user)


def revoke(db: Session, session: LoginSession) -> None:
    now = datetime.now(UTC)
    statement = (
        update(LoginSession)
        .where(LoginSession.id == session.id, LoginSession.revoked_at.is_(None), LoginSession.expires_at > now)
        .values(revoked_at=now)
        .returning(LoginSession.id)
        .execution_options(synchronize_session=False)
    )
    if db.scalar(statement) is None:
        raise HTTPException(401, 'Session unavailable')


@router.post('/auth/refresh')
def refresh(actor: Mutation, db: DB, response: Response) -> dict[str, str]:
    revoke(db, actor[1])
    issue(db, actor[0], response, actor[1].absolute_expires_at)
    return profile(actor[0])


@router.post('/auth/logout', status_code=204)
def logout(actor: Mutation, db: DB, response: Response) -> None:
    revoke(db, actor[1])
    db.commit()
    response.delete_cookie(COOKIE)
    response.delete_cookie(CSRF)


@router.get('/users/me')
def me(actor: Identity) -> dict[str, str]:
    return profile(actor[0])


def workspace_data(workspace: Workspace) -> dict[str, str]:
    return {'id': str(workspace.id), 'name': workspace.name}


@router.post('/workspaces', status_code=201)
def create_workspace(body: WorkspaceInput, actor: Mutation, db: DB) -> dict[str, str]:
    workspace = Workspace(owner_id=actor[0].id, name=body.name)
    db.add(workspace)
    db.flush()
    db.add(Membership(workspace_id=workspace.id, user_id=actor[0].id, role='owner'))
    db.commit()
    return workspace_data(workspace)


@router.get('/workspaces')
def list_workspaces(actor: Identity, db: DB, response: Response, after: UUID | None = None, limit: int = Query(100, ge=1, le=100)) -> list[dict[str, str]]:
    query = select(Workspace).join(Membership).where(Membership.user_id == actor[0].id, Workspace.status == 'active')
    if after is not None:
        query = query.where(Workspace.id > after)
    rows = list(db.scalars(query.order_by(Workspace.id).limit(limit + 1)))
    if len(rows) > limit:
        response.headers['X-Next-Cursor'] = str(rows[limit-1].id)
    return [workspace_data(row) for row in rows[:limit]]


def authorized(db: Session, user: User, workspace_id: UUID, write: bool = False) -> Workspace:
    if workspace_role(db, user.id, workspace_id) is None:
        raise HTTPException(404, 'Workspace not found')
    query = select(Workspace).where(Workspace.id == workspace_id, Workspace.status == 'active')
    if write:
        query = query.with_for_update()
    workspace = db.scalar(query.execution_options(populate_existing=True))
    role = workspace_role(db, user.id, workspace_id)
    if workspace is None or role is None or (write and role not in ('owner', 'editor')):
        raise HTTPException(404, 'Workspace not found')
    return workspace


@router.get('/workspaces/{workspace_id}')
def get_workspace(workspace_id: UUID, actor: Identity, db: DB) -> dict[str, str]:
    return workspace_data(authorized(db, actor[0], workspace_id))


@router.patch('/workspaces/{workspace_id}')
def rename_workspace(workspace_id: UUID, body: WorkspaceInput, actor: Mutation, db: DB) -> dict[str, str]:
    workspace = authorized(db, actor[0], workspace_id, write=True)
    workspace.name = body.name
    db.commit()
    return workspace_data(workspace)


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    display_name: str = Field(min_length=1, max_length=120)


@router.patch('/users/me')
def update_profile(body: ProfileInput, actor: Mutation, db: DB) -> dict[str, str]:
    actor[0].display_name = body.display_name
    db.commit()
    return profile(actor[0])


class Reauthenticate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    password: str = Field(min_length=12, max_length=256)


def confirm_password(body: Reauthenticate, actor: Mutation, db: DB, request: Request) -> None:
    admit_shared(db, request, 'delete')
    if not verify_password(body.password, actor[0].password_hash):
        raise HTTPException(401, 'Invalid credentials')


@router.delete('/workspaces/{workspace_id}', status_code=202)
def request_workspace_deletion(workspace_id: UUID, actor: Mutation, db: DB, body: Reauthenticate, request: Request) -> dict[str, str]:
    from app.db.models import OutboxEvent

    confirm_password(body, actor, db, request)

    workspace = db.scalar(select(Workspace).where(Workspace.id == workspace_id, Workspace.owner_id == actor[0].id).with_for_update())
    if workspace is None:
        raise HTTPException(404, 'Workspace not found')
    if workspace.status == 'active':
        workspace.status = 'deleting'
        db.add(OutboxEvent(kind='delete_workspace', target_id=workspace.id))
        db.commit()
    return {'status': 'deleting'}


@router.delete('/users/me', status_code=202)
def request_account_deletion(actor: Mutation, db: DB, body: Reauthenticate, request: Request) -> dict[str, str]:
    from app.db.models import OutboxEvent

    confirm_password(body, actor, db, request)
    user = db.scalar(select(User).where(User.id == actor[0].id).with_for_update())
    if user is None or user.status != 'active':
        raise HTTPException(401, 'Authentication required')
    user.status = 'disabled'
    db.execute(update(LoginSession).where(LoginSession.user_id == user.id).values(revoked_at=datetime.now(UTC)))
    for workspace in db.scalars(select(Workspace).where(Workspace.owner_id == user.id).order_by(Workspace.id).with_for_update()):
        if workspace.status == 'active':
            workspace.status = 'deleting'
            db.add(OutboxEvent(kind='delete_workspace', target_id=workspace.id))
    db.add(OutboxEvent(kind='delete_account', target_id=user.id))
    db.commit()
    return {'status': 'deleting'}


@router.put('/workspaces/{workspace_id}/documents/{document_id}/grants/{user_id}', status_code=204)
def grant_document(workspace_id: UUID, document_id: UUID, user_id: UUID, actor: Mutation, db: DB) -> None:
    from app.db.models import Document, DocumentGrant

    workspace = authorized(db, actor[0], workspace_id, write=True)
    if workspace.owner_id != actor[0].id:
        raise HTTPException(404, 'Workspace not found')
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.workspace_id == workspace_id, Document.status == 'active'))
    if doc is None or workspace_role(db, user_id, workspace_id) is None:
        raise HTTPException(404, 'Document or member not found')
    if db.get(DocumentGrant, (workspace_id, document_id, user_id)) is None:
        db.add(DocumentGrant(workspace_id=workspace_id, document_id=document_id, user_id=user_id))
    db.commit()


@router.delete('/workspaces/{workspace_id}/documents/{document_id}/grants/{user_id}', status_code=204)
def revoke_document(workspace_id: UUID, document_id: UUID, user_id: UUID, actor: Mutation, db: DB) -> None:
    from app.db.models import DocumentGrant

    workspace = authorized(db, actor[0], workspace_id, write=True)
    if workspace.owner_id != actor[0].id:
        raise HTTPException(404, 'Workspace not found')
    grant = db.get(DocumentGrant, (workspace_id, document_id, user_id))
    if grant is not None:
        db.delete(grant)
    db.commit()


@router.delete('/workspaces/{workspace_id}/documents/{document_id}', status_code=202)
def request_document_deletion(workspace_id: UUID, document_id: UUID, actor: Mutation, db: DB,
                              body: Reauthenticate, request: Request) -> dict[str, str]:
    from app.db.models import Document, OutboxEvent

    confirm_password(body, actor, db, request)
    workspace = authorized(db, actor[0], workspace_id, write=True)
    if workspace.owner_id != actor[0].id:
        raise HTTPException(404, 'Document not found')
    doc = db.scalar(select(Document).where(Document.id == document_id,
        Document.workspace_id == workspace_id).with_for_update())
    if doc is None:
        raise HTTPException(404, 'Document not found')
    if doc.status == 'active':
        doc.status = 'deleting'
        db.add(OutboxEvent(kind='delete_document', target_id=doc.id, workspace_id=workspace_id))
        db.commit()
    return {'status': 'deleting'}
