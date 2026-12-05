import os
from pathlib import Path

STORAGE_DIR = os.getenv("STORAGE_DIR", "./storage")


def _storage_root() -> Path:
    root = Path(STORAGE_DIR).resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        root.chmod(0o700)
    except OSError:
        # The deployment must still enforce private storage permissions at the volume level.
        pass
    return root


def save_file(content: bytes, doc_id: str, ext: str) -> str:
    """Save a file outside the database with owner-only permissions on local disk."""
    root = _storage_root()
    safe_ext = ext.lower()
    if safe_ext not in {".pdf", ".jpg", ".jpeg", ".png"}:
        raise ValueError("Unsupported storage extension")
    path = root / f"{doc_id}{safe_ext}"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as file_handle:
            file_handle.write(content)
        try:
            path.chmod(0o600)
        except OSError:
            pass
    except Exception:
        try:
            path.unlink(missing_ok=True)
        finally:
            raise
    return str(path)


def delete_file(path: str) -> None:
    root = _storage_root()
    target = Path(path).resolve()
    if target.parent != root:
        raise ValueError("Refusing to delete a file outside the configured storage directory")
    if target.exists() and target.is_file():
        target.unlink()
