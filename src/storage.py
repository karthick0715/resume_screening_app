"""Safe storage of uploaded files.

Uploaded files are untrusted. They are:
  * accepted only with an allowed extension and a matching file signature,
  * size-checked,
  * stored under a random server-side name (the original name is kept only as
    metadata, run through ``secure_filename`` for display/downloads),
  * never executed, and
  * resolved only through IDs, so no client-supplied path ever reaches the disk.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import uuid
from pathlib import Path

from werkzeug.utils import secure_filename


class UploadRejected(ValueError):
    pass


def file_extension(filename: str) -> str:
    return os.path.splitext(filename or "")[1].lower().lstrip(".")


def display_name(filename: str) -> str:
    """Keep only the final path component (folder uploads send 'dir/a.pdf')
    and make it safe. Falls back to a generic name if nothing is left."""
    base = (filename or "").replace("\\", "/").split("/")[-1]
    safe = secure_filename(base)
    if not safe or "." not in safe:
        ext = file_extension(base)
        safe = f"resume.{ext}" if ext else "resume"
    return safe[:180]


def check_signature(data: bytes, ext: str) -> None:
    if ext == "pdf" and not data.lstrip()[:5].startswith(b"%PDF"):
        raise UploadRejected("The file has a .pdf extension but is not a PDF.")
    if ext == "docx" and not data.startswith(b"PK\x03\x04"):
        raise UploadRejected("The file has a .docx extension but is not a Word document.")
    if ext == "txt" and b"\x00" in data[:4096]:
        raise UploadRejected("The .txt file looks like binary data, not text.")


def validate_upload(filename: str, data: bytes, allowed: set, max_bytes: int) -> str:
    ext = file_extension(filename)
    if ext not in allowed:
        raise UploadRejected(
            f"Unsupported file type '.{ext}'. Allowed: " + ", ".join(sorted(allowed)).upper())
    if not data:
        raise UploadRejected("The file is empty.")
    if len(data) > max_bytes:
        raise UploadRejected(
            f"The file is larger than the {max_bytes // (1024 * 1024)} MB limit.")
    check_signature(data, ext)
    return ext


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FileStore:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _dir(self, group: str) -> Path:
        # group ids are generated server-side (uuid hex); validate anyway
        if not group or not all(ch in "0123456789abcdef" for ch in group):
            raise ValueError("invalid storage group")
        return self.root / group

    def save(self, group: str, data: bytes, ext: str) -> str:
        d = self._dir(group)
        d.mkdir(parents=True, exist_ok=True)
        stored = f"{uuid.uuid4().hex}.{ext}"
        (d / stored).write_bytes(data)
        return stored

    def path(self, group: str, stored_name: str) -> Path:
        p = (self._dir(group) / stored_name).resolve()
        if self.root not in p.parents:
            raise ValueError("path traversal blocked")
        return p

    def delete(self, group: str, stored_name: str) -> None:
        try:
            self.path(group, stored_name).unlink(missing_ok=True)
        except (OSError, ValueError):
            pass

    def delete_group(self, group: str) -> None:
        try:
            shutil.rmtree(self._dir(group), ignore_errors=True)
        except ValueError:
            pass
