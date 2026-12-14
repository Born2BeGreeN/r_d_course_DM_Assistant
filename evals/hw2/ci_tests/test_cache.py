"""Disposable cache-format fixtures, never model or benchmark evidence."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from evals.hw2.ci import verify_ollama_cache


class CacheVerification(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'blobs').mkdir()
        self.tag = 'qwen3-hw4-instruct:4b'
        self.path = self.root/'manifests-v2/ollama.com/library/qwen3-hw4-instruct/4b'
        self.path.parent.mkdir(parents=True)
        self.model = self.blob(b'disposable model fixture', 'model')
        self.canonical = dict(schemaVersion=2,mediaType='application/vnd.docker.distribution.manifest.v2+json',
                              config=self.blob(b'config','config'),layers=[self.model])
        self.raw = json.dumps(self.canonical).encode()
        self.expected = hashlib.sha256(self.raw).hexdigest()
        self.path.write_bytes(self.raw)

    def blob(self, raw, kind):
        checksum = hashlib.sha256(raw).hexdigest()
        (self.root/'blobs'/('sha256-'+checksum)).write_bytes(raw)
        return dict(digest='sha256:'+checksum,size=len(raw),mediaType=kind)

    def wrap(self):
        wrapper = dict(self.canonical, layers=self.canonical['layers']+[
            self.blob(self.raw,self.canonical['mediaType'])])
        self.path.write_text(json.dumps(wrapper))
        return wrapper

    def test_direct_manifest(self):
        self.assertFalse(verify_ollama_cache(self.root,self.tag,self.expected)['wrapper'])

    def test_base_and_alias_resolve_separate_tags(self):
        base_path = self.root/'manifests-v2/ollama.com/library/qwen3/4b-instruct-2507-q4_K_M'
        base_path.parent.mkdir(parents=True)
        base_path.write_bytes(self.raw+b'\n')
        expected = hashlib.sha256(base_path.read_bytes()).hexdigest()
        base = 'qwen3:4b-instruct-2507-q4_K_M'
        self.assertEqual(verify_ollama_cache(self.root,base,expected)['canonical_model_digest'], expected)
        with self.assertRaises(ValueError):
            verify_ollama_cache(self.root,self.tag,expected)

    def test_equivalent_local_wrapper(self):
        self.wrap()
        legacy = self.root/'manifests/registry.ollama.ai/library/qwen3-hw4-instruct/4b'
        legacy.parent.mkdir(parents=True)
        self.path.rename(legacy)
        self.assertTrue(verify_ollama_cache(self.root,self.tag,self.expected)['wrapper'])

    def test_wrong_reference_rejected(self):
        self.wrap()
        with self.assertRaises(ValueError):verify_ollama_cache(self.root,self.tag,'0'*64)

    def test_extra_effective_layer_rejected(self):
        wrapper=self.wrap();wrapper['layers'].insert(0,self.blob(b'changed system','system'))
        self.path.write_text(json.dumps(wrapper))
        with self.assertRaisesRegex(ValueError,'effective layers'):verify_ollama_cache(self.root,self.tag,self.expected)

    def test_corrupt_weight_rejected(self):
        self.wrap()
        (self.root/'blobs'/self.model['digest'].replace(':','-')).write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError,'checksum'):verify_ollama_cache(self.root,self.tag,self.expected)

    def test_corrupt_canonical_manifest_rejected(self):
        self.wrap()
        (self.root/'blobs'/('sha256-'+self.expected)).write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'checksum'):verify_ollama_cache(self.root,self.tag,self.expected)


if __name__ == '__main__':unittest.main()
