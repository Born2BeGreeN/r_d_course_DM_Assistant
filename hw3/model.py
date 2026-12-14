import os
import re
import subprocess
import sys

from hw3 import DEFAULT_LOCAL_MODEL
from hw3.contracts import ROOT, decode, encode


class ModelError(RuntimeError):
    pass


class CostBudgetExceeded(ModelError):
    pass


class OllamaAdapter:
    def __init__(self, model=DEFAULT_LOCAL_MODEL, think=None, num_batch=None):
        if not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,128}', model):
            raise ValueError('Invalid model tag')
        self.model = model
        if think is not None and type(think) is not bool:
            raise ValueError('think must be None or bool')
        self.think = False if think is None and model == DEFAULT_LOCAL_MODEL else think
        if num_batch is not None and (type(num_batch) is not int or num_batch not in (16,32,64,128,256,512)):
            raise ValueError('Invalid local batch size')
        self.num_batch = num_batch
        self.identity = {'tag': model, 'digest': 'unverified'}
        self.local_verified = False
        self.response_schema = None

    def request(self, path, body=None, timeout=30):
        env = {k: v for k, v in os.environ.items() if k.upper() not in ('PYTHONPATH', 'PYTHONHOME')}
        try:
            result = subprocess.run([sys.executable, '-s', '-m', 'hw3.ollama_transport'],
                                    cwd=ROOT, env=env, input=encode({'path': path, 'body': body, 'timeout': timeout}),
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        except subprocess.TimeoutExpired as error:
            raise TimeoutError('model_timeout') from error
        if result.returncode:
            raise ModelError('local_ollama_unavailable_or_rejected')
        return decode(result.stdout)

    def inspect(self, timeout=10):
        tags = self.request('/api/tags', timeout=timeout)
        match = next((m for m in tags['models'] if m.get('name') == self.model), None)
        if match is None or not re.fullmatch('[a-f0-9]{64}', match.get('digest', '')):
            raise ModelError('candidate_not_installed')
        if ('cloud' in self.model.lower() or match.get('remote_model') or match.get('remote_host')
                or match.get('size', 0) < 1000000):
            raise ModelError('remote_models_disabled')
        self.identity = {'tag': self.model, 'digest': match['digest']}
        self.local_verified = True
        return self.identity

    def chat(self, messages, tools, max_output, context, timeout):
        if not self.local_verified:
            raise ModelError('local_model_inspection_required')
        # Ollama templates expose a single .System; preserve all leading host instructions.
        # User/tool content is never promoted into the system message.
        prefix = 0
        while prefix < len(messages) and messages[prefix].get('role') == 'system':
            prefix += 1
        if prefix > 1:
            messages = [{'role': 'system', 'content': '\n\n'.join(m['content'] for m in messages[:prefix])},
                        *messages[prefix:]]
        if self.think is False and self.model.startswith('qwen3'):
            hint = (ROOT/'prompts/hw3/qwen3_nothink_v1.txt').read_text(encoding='utf-8').strip()
            if messages and messages[0].get('role') == 'system':
                messages = [{**messages[0], 'content': messages[0]['content']+'\n'+hint}, *messages[1:]]
            else:
                messages = [{'role': 'system', 'content': hint}, *messages]
        body = {'model': self.model, 'messages': messages, 'tools': tools,
                            'stream': False, 'options': {'temperature': 0, 'num_predict': max_output,
                                                        'num_ctx': context}}
        if self.think is not None:
            body['think'] = self.think
        if self.num_batch is not None:
            body['options']['num_batch'] = self.num_batch
        if self.response_schema is not None:
            body['format'] = self.response_schema
        return self.request('/api/chat', body, timeout)
