"""Local content-addressed blob storage for immutable project evidence."""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import tempfile


class EvidenceIntegrityError(RuntimeError):
    """Stored evidence does not match its recorded content digest."""


class EvidenceBlobStore:
    """Filesystem blob store; project metadata and authorization live elsewhere.

    Blobs are named only by SHA-256 digest, never by user-supplied filenames.
    The default limit is deliberately modest for the first site-evidence slice.
    """

    def __init__(self, root: str | Path, *, max_bytes: int = 25 * 1024 * 1024):
        self.root = Path(root).expanduser().resolve()
        self.max_bytes = max_bytes
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, content: bytes) -> tuple[str, int]:
        if not isinstance(content, bytes):
            raise TypeError("Evidence content must be bytes")
        if not content:
            raise ValueError("Evidence content must not be empty")
        if len(content) > self.max_bytes:
            raise ValueError(f"Evidence exceeds {self.max_bytes} byte limit")
        digest = sha256(content).hexdigest()
        destination = self._path(digest)
        destination.parent.mkdir(parents=True, exist_ok=True)

        if destination.exists():
            self._verify(destination, digest)
            return digest, len(content)

        fd, temporary_name = tempfile.mkstemp(
            prefix=".evidence-", suffix=".tmp", dir=destination.parent
        )
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary_name, destination)
            except FileExistsError:
                self._verify(destination, digest)
            finally:
                os.unlink(temporary_name)
        except Exception:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            raise
        self._verify(destination, digest)
        return digest, len(content)

    def get(self, digest: str) -> bytes:
        path = self._path(digest)
        try:
            content = path.read_bytes()
        except FileNotFoundError as exc:
            raise KeyError(digest) from exc
        if sha256(content).hexdigest() != digest:
            raise EvidenceIntegrityError(f"Evidence blob failed SHA-256 check: {digest}")
        return content

    def _path(self, digest: str) -> Path:
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError("Invalid SHA-256 digest")
        path = (self.root / digest[:2] / digest).resolve()
        if self.root not in path.parents:
            raise ValueError("Evidence path escapes storage root")
        return path

    @staticmethod
    def _verify(path: Path, digest: str) -> None:
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise EvidenceIntegrityError(f"Existing blob failed SHA-256 check: {digest}")
