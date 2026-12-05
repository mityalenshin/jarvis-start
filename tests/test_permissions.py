import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install


@unittest.skipUnless(os.name == "posix", "POSIX runtime permissions")
class ReleasePermissions(unittest.TestCase):
    def test_private_invitation_and_shared_runtime_after_checkout(self):
        version = "V1.0.5"
        prefix = "jarvis-life-" + version
        catalog = [dict(id=str(n), name=f"Method {n}", default="base") for n in range(84)]
        files = {
            "library/catalog.json": json.dumps(catalog).encode(),
            "base-selection.json": json.dumps([[r["id"], r["name"]] for r in catalog]).encode(),
            "bin/jarvis": b"#!/bin/sh\nexit 0\n",
        }
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            for name in (prefix, prefix + "/library", prefix + "/bin"):
                entry = tarfile.TarInfo(name)
                entry.type = tarfile.DIRTYPE
                entry.mode = 0o755
                tar.addfile(entry)
            for name, content in files.items():
                entry = tarfile.TarInfo(prefix + "/" + name)
                entry.mode = 0o755 if name == "bin/jarvis" else 0o644
                entry.size = len(content)
                tar.addfile(entry, io.BytesIO(content))
        payload = archive.getvalue()
        previous = os.umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as temp:
                work = Path(temp)
                with patch.object(install, "call", return_value=io.BytesIO(payload)):
                    root = install.checkout(work, {"version": version,
                        "sha256": hashlib.sha256(payload).hexdigest()}, "test-only", None)
                install.save(work / "invitation", b"test-only")
                self.assertEqual(stat.S_IMODE(work.stat().st_mode), 0o700)
                self.assertEqual(stat.S_IMODE((work / "invitation").stat().st_mode), 0o600)
                for directory in (root, root / "bin", root / "library"):
                    self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o755)
                self.assertEqual(stat.S_IMODE((root / "bin/jarvis").stat().st_mode), 0o755)
                self.assertEqual(os.umask(0o077), 0o077)
        finally:
            os.umask(previous)


if __name__ == "__main__":
    unittest.main()
