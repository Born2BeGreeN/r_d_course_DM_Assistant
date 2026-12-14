"""Pinned local Ollama inputs shared by Linux CI and the isolated HW4 quality replay."""
import json
from pathlib import Path


PROTOCOL = Path(__file__).with_name('policies')/'run_protocol_v5.json'
_binding = json.loads(PROTOCOL.read_bytes())
PROFILE = {
    'ollama_version': _binding['ollama_version'],
    'ollama_image': 'ollama/ollama@sha256:8079c3b9ed3c128e1eb2f5f59157f5ad895b7050eb8a9fcd4c06f496b282c3fd',
    'base_model': 'qwen3:4b-instruct-2507-q4_K_M',
    'base_digest': '0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0',
    'modelfile': 'prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile',
    'modelfile_sha256': '90ca763678ff60cf61ba9c386a166dda49889a4b38a2991526f0a0d1a267d654',
    'model': _binding['model'],
    'model_digest': _binding['model_digest'],
}


def manifest_path(cache, model):
    name, tag = model.split(':')
    v2 = cache/'manifests-v2/ollama.com/library'/name/tag
    return v2 if v2.is_file() else cache/'manifests/registry.ollama.ai/library'/name/tag
