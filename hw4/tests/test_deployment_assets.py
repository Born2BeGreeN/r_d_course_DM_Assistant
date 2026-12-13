"""Container asset setup uses only five allowed files. These checks use tiny offline fixtures."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hw4.deployment import assets


class PublicAssetBundleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name) / "public-inputs"
        self.source.mkdir()
        self.bundle = Path(temporary.name) / "bundle"
        self.sample = b'{"sample":"public tokenizer fixture"}\n'
        self.asset = assets.Asset("tokenizer/sample.json", sha256(self.sample).hexdigest(), "https://unused.invalid")
        self.input = self.source / self.asset.path
        self.input.parent.mkdir()
        self.input.write_bytes(self.sample)
        self.installed = self.bundle / self.asset.path
        self.enterContext(patch.object(assets, "ASSETS", (self.asset,)))
        self.enterContext(patch.object(assets, "urlopen", side_effect=AssertionError("unexpected download")))

    def test_copy_allowlisted_input_reuse_and_verify(self):
        (self.source / "unrelated.txt").write_bytes(b"excluded synthetic fixture")
        assets.prepare(self.bundle, self.source)
        self.assertEqual(self.installed.read_bytes(), self.sample)
        self.assertFalse((self.bundle / "unrelated.txt").exists())
        self.input.unlink()
        assets.prepare(self.bundle, self.source)
        assets.verify(self.bundle)

    def test_missing_damaged_and_foreign_files_fail(self):
        assets.prepare(self.bundle, self.source)
        self.installed.unlink()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            assets.verify(self.bundle)
        self.input.write_bytes(b"damaged source")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            assets.prepare(self.bundle, self.source)
        self.assertFalse(self.installed.exists())
        self.input.write_bytes(self.sample)
        assets.prepare(self.bundle, self.source)
        self.installed.write_bytes(b"damaged bundle")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            assets.verify(self.bundle)
        assets.prepare(self.bundle, self.source)
        (self.bundle / "unrelated.txt").write_bytes(b"unlisted fixture")
        with self.assertRaisesRegex(ValueError, "Unexpected entry"):
            assets.verify(self.bundle)
