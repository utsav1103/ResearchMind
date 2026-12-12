import os
import subprocess
from io import BytesIO
from uuid import uuid4

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("argon2")
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base, Membership, User, Workspace
from app.security.authorization import workspace_role
from app.security.credentials import (
    hash_password,
    new_session_token,
    token_digest,
    verify_password,
)
from app.services.storage import LocalStorage


def test_password():
    encoded = hash_password('a long test password')
    assert encoded.startswith('$argon2id$')
    assert verify_password('a long test password', encoded)
    assert not verify_password('incorrect', encoded)
    assert not verify_password('incorrect', 'invalid')
    with pytest.raises(ValueError):
        hash_password('1234567')
    assert verify_password('12345678', hash_password('12345678'))


def test_tokens():
    raw, digest = new_session_token()
    assert digest == token_digest(raw) and raw != digest
    assert new_session_token()[0] != raw


def test_storage(tmp_path):
    storage = LocalStorage(tmp_path, max_bytes=8)
    w, d = uuid4(), uuid4()
    path = storage.put(w, d, BytesIO(b'example'))
    assert path.read_bytes() == b'example'
    with pytest.raises(FileExistsError):
        storage.put(w, d, BytesIO(b'other'))
    with pytest.raises(ValueError):
        storage.put(w, uuid4(), BytesIO(b'123456789'))
    assert list(path.parent.iterdir()) == [path]
    assert not storage.path(uuid4(), d).exists()
    storage.delete(w, d)
    storage.delete(w, d)
    assert not path.exists()


def test_symlink(tmp_path):
    storage = LocalStorage(tmp_path / 'private')
    w = uuid4()
    link = storage.root / str(w)
    outside = tmp_path / 'outside'
    outside.mkdir()
    if os.name == 'nt':
        # Directory junctions test real path resolution without symlink privileges.
        subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(link), str(outside)], check=True)
    else:
        link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        storage.path(w, uuid4())


def test_workspace_isolation_sqlite():
    # Query logic only; PostgreSQL constraints and migrations require separate integration tests.
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        owner = User(email='owner@example.invalid', password_hash='fixture')
        admin = User(email='admin@example.invalid', password_hash='fixture', role='admin')
        db.add_all([owner, admin]); db.flush()
        workspace = Workspace(owner_id=owner.id, name='Private')
        db.add(workspace); db.flush()
        db.add(Membership(workspace_id=workspace.id, user_id=owner.id, role='owner')); db.flush()
        assert workspace_role(db, owner.id, workspace.id) == 'owner'
        assert workspace_role(db, admin.id, workspace.id) is None
        workspace.status = 'deleting'; db.flush()
        assert workspace_role(db, owner.id, workspace.id) is None
    engine.dispose()
