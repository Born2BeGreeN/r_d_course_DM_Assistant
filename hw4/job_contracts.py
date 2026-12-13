"""One bounded job: a public, cited scene brief drawn from two approved documents."""
from typing import Annotated, Literal

from pydantic import Field, ValidationError, field_validator, model_validator

from hw4.answer_cache import _PRIVATE, canonical
from hw4.http_contracts import AskResponse, HexId, WireModel
from hw4.public_output import _UNSAFE, document_hash, public_document_hashes
from hw4.privacy import redact_nested
from hw4.retrieval_guard import instruction_in


DocumentId = Annotated[str, Field(min_length=1, max_length=128, pattern=r'^[a-z0-9][a-z0-9_-]*$')]
JobReason = Literal['worker_interrupted', 'owner_unavailable', 'invalid_brief', 'insufficient_evidence',
                    'daily_token_limit', 'controls_unavailable', 'capacity_exhausted', 'provider_timeout',
                    'provider_error', 'provider_429', 'provider_5xx', 'provider_transport', 'provider_protocol',
                    'model_call_timeout', 'cost_budget', 'output_rejected', 'runtime_deadline', 'internal_error',
                    'untrusted_retrieval', 'runtime_stopped']


class PreparationBrief(WireModel):
    # Two lookups fit the shared planner's two-search limit. The client selects the
    # sources; task instructions, public scope and allowed tools are server-owned.
    source_ids: list[DocumentId] = Field(min_length=2, max_length=2)

    @field_validator('source_ids')
    @classmethod
    def published_documents(cls, value):
        if len(set(value)) != 2 or not {document_hash(v) for v in value} <= public_document_hashes():
            raise ValueError('invalid_brief')
        return value

    def question(self):
        left, right = self.source_ids
        return (
            'Prepare a short Ukrainian scene briefing for the DM. Give one concrete, '
            'source-supported detail from each of the following public documents. '
            f'Use search_adventure with document_id filter {left}, then {right}. '
            'Cite evidence from both documents. If either lacks evidence, abstain.'
        )

    def validate_result(self, raw, public_refs, api_keys, trace_id):
        """Recheck the publishable wire schema and selected public references before storage or GET."""
        try:
            if isinstance(raw, (bytes, str)):
                if len(raw) > 65536:
                    raise ValueError('invalid_size')
                result = AskResponse.model_validate_json(raw)
            else:
                data = raw.model_dump() if isinstance(raw, AskResponse) else raw
                result = AskResponse.model_validate(data)
            content = canonical(result.model_dump())
            if len(content) > 65536:
                raise ValueError('invalid_size')
        except (ValidationError, ValueError, TypeError, RecursionError):
            raise ValueError('output_rejected') from None
        published = content.decode('utf8')
        data = result.model_dump()
        if (result.trace_id != trace_id or _UNSAFE.search(result.answer) or _PRIVATE.search(result.answer)
                or instruction_in(data) or redact_nested(data, api_keys) != data
                or any(key in result.answer or key in published for key in api_keys)):
            raise ValueError('output_rejected')
        if result.status != 'answer' or {ref.document_id for ref in result.sources} != set(self.source_ids):
            raise ValueError('insufficient_evidence')
        for source in result.sources:
            ref = source.model_dump()
            if (canonical(ref) not in public_refs or
                    any(_UNSAFE.search(v) for v in ref.values() if isinstance(v, str))):
                raise ValueError('output_rejected')
        return result


class JobRequest(WireModel):
    brief: PreparationBrief


class JobAccepted(WireModel):
    job_id: HexId
    status_url: str = Field(pattern=r'^/jobs/[a-f0-9]{32}$')
    trace_id: HexId

    @model_validator(mode='after')
    def matching_url(self):
        if self.status_url != '/jobs/' + self.job_id:
            raise ValueError('invalid_status_url')
        return self


class JobStatus(WireModel):
    job_id: HexId
    trace_id: HexId
    status: Literal['queued', 'running', 'succeeded', 'failed', 'interrupted']
    expires_at: int = Field(gt=0, description='Expiry in Unix seconds (UTC).')
    reason: JobReason | None = None
    result: AskResponse | None = None

    @model_validator(mode='after')
    def matching_state(self):
        if (self.result is not None) != (self.status == 'succeeded'):
            raise ValueError('invalid_job_result')
        if self.result and (self.result.trace_id != self.trace_id or self.result.status != 'answer'):
            raise ValueError('invalid_job_result')
        if (self.reason is not None) != (self.status in ('failed', 'interrupted')):
            raise ValueError('invalid_job_reason')
        if (self.reason == 'worker_interrupted') != (self.status == 'interrupted'):
            raise ValueError('invalid_job_reason')
        return self
