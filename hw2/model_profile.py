"""Pinned local generator and judge for the HW2 v5 evaluation."""
from src.ollama import OllamaConfig, OllamaProvider
from src.providers import Sampling


MODEL = 'qwen3-hw4-instruct:4b'
MODEL_DIGEST = '6eff52c679b27994bd99695fa11a2b52f0c49d24fc6953e790447fde6b9f1109'
OLLAMA_VERSION = '0.40.21'


def provider(output):
    return OllamaProvider(OllamaConfig(model=MODEL, context_size=8192, timeout_s=180,
                                       sampling=Sampling(0, .9, output), think=False))


def check_runtime(runtime):
    model = runtime.get('model') or {}
    if (not runtime.get('ready') or model.get('digest') != MODEL_DIGEST
            or model.get('name') != MODEL or runtime.get('version', {}).get('version') != OLLAMA_VERSION):
        raise ValueError('Active HW2 model name, artifact or local Ollama version differs from the frozen profile')
