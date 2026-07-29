from __future__ import annotations

import importlib.util
import hashlib
import json
from pathlib import Path
import shutil
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT.parents[1] / "work" / "package-tests"
SCRIPT = ROOT / "scripts/dev/build_package.py"


class PackageBuilderTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        specification = importlib.util.spec_from_file_location("build_package", SCRIPT)
        self.module = importlib.util.module_from_spec(specification)
        assert specification and specification.loader
        specification.loader.exec_module(self.module)

    def test_package_has_single_root_manifest_and_checksum(self) -> None:
        output = WORK / "skill.zip"
        self.module.build(output)
        with zipfile.ZipFile(output) as archive:
            names = archive.namelist()
            self.assertTrue(all(name.startswith("b2b-outreach-skill/") for name in names))
            self.assertNotIn("b2b-outreach-skill/README.md", names)
            self.assertFalse(any("tests/" in name or "scripts/dev/" in name for name in names))
            self.assertFalse(any(".egg-info/" in name or "__pycache__/" in name for name in names))
            manifest = json.loads(archive.read("b2b-outreach-skill/PACKAGE_MANIFEST.json"))
            listed = {f"b2b-outreach-skill/{item['path']}" for item in manifest["files"]}
            self.assertEqual(listed, set(names) - {"b2b-outreach-skill/PACKAGE_MANIFEST.json"})
            for item in manifest["files"]:
                payload = archive.read(f"b2b-outreach-skill/{item['path']}")
                self.assertEqual(item["sha256"], hashlib.sha256(payload).hexdigest())
                self.assertEqual(item["size"], len(payload))
        self.assertTrue(output.with_suffix(".zip.sha256").is_file())
