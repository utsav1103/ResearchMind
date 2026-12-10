"""Private local blob storage using server-generated UUID paths.

The root must be an application-owned private directory, not a shared mount
writable by untrusted local users. PDF content validation is a Phase 3 concern.
"""
import os
import shutil
import tempfile
from pathlib import Path
from typing import Protocol
from uuid import UUID


class BinaryReader(Protocol):
    def read(self, size: int, /) -> bytes: ...


class LocalStorage:
    def __init__(self, root: Path, max_bytes: int = 50 * 1024 * 1024) -> None:
        if max_bytes <= 0:
            raise ValueError('Invalid storage limit')
        self.root = root.resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.max_bytes = max_bytes

    def path(self, workspace: UUID, document: UUID) -> Path:
        if not isinstance(workspace, UUID) or not isinstance(document, UUID):
            raise ValueError('Storage identifiers must be UUIDs')  # noqa: TRY004 - preserve caller contract.
        path = self.root / str(workspace) / f'{document}.pdf'
        if path.resolve() != path:
            raise ValueError('Symlink storage path rejected')
        return path

    def put(self, workspace: UUID, document: UUID, source: BinaryReader) -> Path:
        target = self.path(workspace, document)
        target.parent.mkdir(mode=0o700, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=target.parent)
        try:
            with os.fdopen(fd, 'wb') as out:
                size = 0
                while block := source.read(65536):
                    size += len(block)
                    if size > self.max_bytes:
                        raise ValueError('Storage size limit exceeded')
                    out.write(block)
                if not size:
                    raise ValueError('Empty file')
                out.flush()
                os.fsync(out.fileno())
            os.link(name, target)  # Atomic publication without overwriting existing blobs.
        finally:
            Path(name).unlink(missing_ok=True)
        return target

    def delete(self, workspace: UUID, document: UUID) -> None:
        self.path(workspace, document).unlink(missing_ok=True)

    def delete_workspace(self, workspace: UUID) -> None:
        """Remove orphan and staged blobs in a private, fenced workspace directory."""
        directory = self.path(workspace, UUID(int=0)).parent
        if directory.is_symlink():
            raise ValueError('Symlink storage directory rejected')
        if directory.exists():
            shutil.rmtree(directory)
