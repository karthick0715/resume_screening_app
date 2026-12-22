"""Create resume_screening_app.zip next to this folder, without runtime data.

    python package_zip.py
"""
from __future__ import annotations

import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXCLUDE_DIRS = {"data", "__pycache__", ".venv", "venv", ".pytest_cache", ".git"}
EXCLUDE_SUFFIXES = {".pyc", ".db", ".log"}


def main() -> None:
    target = HERE.parent / "resume_screening_app.zip"
    n = 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(HERE.rglob("*")):
            rel = p.relative_to(HERE)
            if p.is_dir() or set(rel.parts) & EXCLUDE_DIRS or p.suffix in EXCLUDE_SUFFIXES:
                continue
            z.write(p, Path("resume_screening_app") / rel)
            n += 1
    print(f"Wrote {target} ({n} files)")


if __name__ == "__main__":
    main()
