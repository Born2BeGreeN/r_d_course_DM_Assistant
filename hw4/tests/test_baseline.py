import tempfile
import unittest
from pathlib import Path
from hw4.baseline import sha, verify


class IntegrityTests(unittest.TestCase):
    def test_mutation_and_missing_source_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'gold.json'
            source.write_bytes(b'original')
            manifest = {'gold.json': sha(source)}
            self.assertEqual(verify(root, manifest), [])
            source.write_bytes(b'changed')
            self.assertEqual(verify(root, manifest), ['gold.json'])
            source.unlink()
            self.assertEqual(verify(root, manifest), ['gold.json'])
