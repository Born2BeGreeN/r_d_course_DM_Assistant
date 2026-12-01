"""Bounded structured local calls; failed attempts remain in the trace."""
from dataclasses import asdict
import hashlib
from pydantic import ValidationError
from src.providers import Sampling, ProviderError
from hw2.retrieval import encoded

MODEL = 'qwen2.5:3b'


def request(provider, prompt, payload, schema, calls, phase, output=768):
    base = encoded(payload).decode()
    for attempt in range(2):
        user = base if not attempt else base+'\nReturn only JSON matching the supplied schema. Use only the allowed IDs and fields.'
        estimate = len(prompt.encode())+len(user.encode())+len(encoded(schema.model_json_schema()))+512
        if estimate+output > 8192:
            raise ValueError(f'{phase}: conservative context budget exceeded')
        trace = dict(phase=phase,attempt=attempt+1,user=user,input=payload,
                     system=prompt,system_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                     schema=schema.model_json_schema(),budget=dict(input_upper_bound=estimate,output_reserved=output,window=8192),
                     settings=dict(temperature=0,top_p=.9,output=output,timeout_s=180))
        calls.append(trace)
        try:
            r=provider.generate(text=user,prompt=prompt,schema=schema.model_json_schema(),sampling=Sampling(0,.9,output),timeout_s=180)
        except ProviderError as exc:
            trace['response']=asdict(exc.response)
            raise
        trace['response']=asdict(r)
        if r.error or r.returned_model != MODEL:
            raise ValueError(f'{phase}: model execution failed')
        if r.usage.input_tokens is None or r.usage.input_tokens>estimate or r.usage.input_tokens+output>8192:
            raise ValueError(f'{phase}: missing/excessive input telemetry')
        try:
            if r.finish_status != 'stop':raise ValueError('Incomplete structured response')
            return schema.model_validate_json(r.raw_text)
        except (ValidationError,ValueError) as exc:
            trace['contract_error']=str(exc)
            if attempt:raise

