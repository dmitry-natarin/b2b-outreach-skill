"""Build a portable Skill ZIP from an explicit runtime allowlist."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = "b2b-outreach-skill"
ALLOWED_FILES = ("SKILL.md", "config.example.json", "pyproject.toml", "agents/openai.yaml", "scripts/runtime/outreach.py")
ALLOWED_DIRS = ("src", "schemas", "references", "assets", "examples/synthetic")
EXCLUDED_PARTS = {"__pycache__", ".git", ".pytest_cache"}


def package_files() -> tuple[Path, ...]:
    files = [ROOT / item for item in ALLOWED_FILES]
    for directory in ALLOWED_DIRS:
        files.extend(path for path in (ROOT / directory).rglob("*") if path.is_file() and path.name != ".gitkeep" and not EXCLUDED_PARTS.intersection(path.parts) and not any(part.endswith(".egg-info") for part in path.parts))
    return tuple(sorted(files, key=lambda path: path.relative_to(ROOT).as_posix()))


def build(output: Path) -> tuple[str, ...]:
    target = output.resolve()
    if target.is_relative_to(ROOT):
        raise ValueError("Package output must be outside the repository.")
    checksum_path = target.with_suffix(target.suffix + ".sha256")
    if target.exists() or checksum_path.exists():
        raise ValueError("Package output or checksum already exists; choose a new path.")
    target.parent.mkdir(parents=True, exist_ok=True)
    files = package_files()
    manifest_files = []
    for path in files:
        payload = path.read_bytes()
        manifest_files.append({"path": path.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload)})
    manifest = json.dumps({"package": PACKAGE_ROOT, "manifest_version": 1, "files": manifest_files}, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    entries: list[str] = []
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            relative = path.relative_to(ROOT).as_posix()
            name = f"{PACKAGE_ROOT}/{relative}"
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
            entries.append(name)
        manifest_name = f"{PACKAGE_ROOT}/PACKAGE_MANIFEST.json"
        manifest_info = zipfile.ZipInfo(manifest_name, (1980, 1, 1, 0, 0, 0))
        manifest_info.compress_type = zipfile.ZIP_DEFLATED
        manifest_info.external_attr = 0o644 << 16
        archive.writestr(manifest_info, manifest)
        entries.append(manifest_name)
    checksum_path.write_text(f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {target.name}\n", encoding="ascii")
    return tuple(entries)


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
