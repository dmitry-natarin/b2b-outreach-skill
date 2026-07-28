"""Build a portable Skill ZIP from an explicit runtime allowlist."""

from __future__ import annotations

import argparse
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[2]
ALLOWED_FILES = ("SKILL.md", "README.md", "config.example.json", "pyproject.toml", "agents/openai.yaml", "scripts/runtime/outreach.py")
ALLOWED_DIRS = ("src", "schemas", "references", "assets", "examples/synthetic")
EXCLUDED_PARTS = {"__pycache__", ".git", ".pytest_cache"}


def package_files() -> tuple[Path, ...]:
    files = [ROOT / item for item in ALLOWED_FILES]
    for directory in ALLOWED_DIRS:
        files.extend(path for path in (ROOT / directory).rglob("*") if path.is_file() and not EXCLUDED_PARTS.intersection(path.parts))
    return tuple(sorted(files, key=lambda path: path.relative_to(ROOT).as_posix()))


def build(output: Path) -> tuple[str, ...]:
    target = output.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("Package output must be outside the repository.")
    if target.exists():
        raise ValueError("Package output already exists; choose a new path.")
    target.parent.mkdir(parents=True, exist_ok=True)
    files = package_files()
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(ROOT).as_posix())
    return tuple(path.relative_to(ROOT).as_posix() for path in files)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a runtime-only Skill ZIP")
    parser.add_argument("--output", required=True)
    arguments = parser.parse_args()
    try:
        files = build(Path(arguments.output))
    except ValueError as error:
        parser.error(str(error))
    print("\n".join(files))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
