"""Create and inspect a source-only release without reading runtime data."""

from zipfile import ZipFile, ZIP_DEFLATED
from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root.with_suffix(".zip")
required = [
    "README.md",
    ".env.example",
    "backend/app/main.py",
    "backend/alembic/versions/0001_baseline.py",
    "frontend/package-lock.json",
    "frontend/src/main.tsx",
    "scripts/start.ps1",
    "scripts/setup.ps1",
    "compose.yaml",
    "DEVELOPMENT_STATUS.md",
]
allowed = {
    ".txt",
    ".in",
    ".md",
    ".py",
    ".ini",
    ".json",
    ".ts",
    ".tsx",
    ".html",
    ".css",
    ".cjs",
    ".ps1",
    ".conf",
    ".yaml",
    ".yml",
}
blocked = {
    ".private",
    "node_modules",
    "dist",
    "test-results",
    "playwright-report",
    "__pycache__",
    ".git",
    ".venv",
    ".pytest_cache",
    ".ruff_cache",
}


def source(path):
    for entry in sorted(path.iterdir()):
        if entry.name in blocked or entry.is_symlink():
            continue
        if entry.is_dir():
            yield from source(entry)
        elif entry.suffix in allowed or entry.name in {
            "Dockerfile",
            ".dockerignore",
            ".gitignore",
            ".env.example",
        }:
            yield entry


with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
    for path in source(root):
        archive.write(path, path.relative_to(root.parent))
with ZipFile(target) as archive:
    assert archive.testzip() is None
    assert all(root.name + "/" + s in archive.namelist() for s in required)
    assert all(
        s.startswith(root.name + "/")
        and not (set(Path(s).parts) & (blocked | {".env"}))
        for s in archive.namelist()
    )
    print(target, len(archive.namelist()), "files", target.stat().st_size, "bytes")
