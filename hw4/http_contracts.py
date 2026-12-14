"""Wire contracts and server-owned campaign grants for the versioned HTTP API."""
from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from hw4.service import Principal


@dataclass(frozen=True)
class Grant:
    principal: str
    campaigns: tuple[str, ...] = ()
    can_confirm: bool = False
    can_observe: bool = False

    def __post_init__(self):
        if not isinstance(self.principal, str) or not 1 <= len(self.principal) <= 128:
            raise ValueError('INVALID_PRINCIPAL')
        if (not isinstance(self.campaigns, (list, tuple))
                or any(c not in ('A', 'B') for c in self.campaigns)
                or len(set(self.campaigns)) != len(self.campaigns)
                or type(self.can_confirm) is not bool or (self.can_confirm and not self.campaigns)
                or type(self.can_observe) is not bool):
            raise ValueError('INVALID_CAMPAIGN_GRANT')
        object.__setattr__(self, 'campaigns', tuple(self.campaigns))


def as_grant(authenticated: Grant | Principal) -> Grant:
    if isinstance(authenticated, Principal):
        return Grant(authenticated.principal, (authenticated.campaign,))
    return authenticated


def select_campaign(authenticated, campaign=None, *, require_confirm=False):
    grant = as_grant(authenticated)
    if campaign is None and len(grant.campaigns) == 1:
        campaign = grant.campaigns[0]
    if campaign not in grant.campaigns or (require_confirm and not grant.can_confirm):
        raise HTTPException(403, 'scope_denied')
    return Principal(grant.principal, campaign)


class WireModel(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


SessionId = Annotated[str, Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9_-]+$')]
HexId = Annotated[str, Field(pattern=r'^[a-f0-9]{32}$')]


class AskRequest(WireModel):
    question: str = Field(min_length=1, max_length=8000)
    mode: Literal['public_lookup', 'campaign']
    campaign: Literal['A', 'B'] | None = None
    session_id: SessionId | None = None

    @field_validator('question')
    @classmethod
    def question_bytes(cls, value):
        if not value.strip() or len(value.encode('utf-8')) > 8000:
            raise ValueError('invalid_request')
        return value

    @model_validator(mode='after')
    def scope_parameters(self):
        if self.mode == 'public_lookup' and (self.campaign is not None or self.session_id is not None):
            raise ValueError('public_lookup_is_stateless')
        if self.mode == 'campaign' and self.session_id is None:
            raise ValueError('campaign_session_required')
        return self


class SourceRef(WireModel):
    document_id: str = Field(min_length=1, max_length=256)
    version: str | None = Field(max_length=128)
    pages: list[Annotated[int, Field(ge=1)]] = Field(max_length=128)
    anchor: str | None = Field(max_length=256)
    section: str | None = Field(max_length=256)


class AskResponse(WireModel):
    answer: str = Field(min_length=1, max_length=6000)
    status: Literal['answer', 'abstain', 'denied', 'clarify', 'pending_approval']
    sources: list[SourceRef] = Field(max_length=12)
    response_id: HexId
    trace_id: HexId


ErrorCode = Literal['invalid_request', 'invalid_credentials', 'scope_denied', 'capacity_exhausted',
                    'provider_timeout', 'model_call_timeout', 'provider_429', 'provider_5xx',
                    'provider_transport', 'provider_protocol', 'runtime_deadline', 'cost_budget',
                    'approval_denied', 'approval_conflict', 'approval_expired', 'approval_unavailable', 'unknown_write',
                    'output_rejected', 'request_cancelled', 'internal_error', 'not_found', 'method_not_allowed',
                    'rate_limited', 'daily_token_limit', 'controls_unavailable', 'notebook_unavailable', 'untrusted_input',
                    'untrusted_retrieval']


class ErrorResponse(WireModel):
    error: ErrorCode
    http_status: int = Field(ge=400, le=599)
    trace_id: HexId


class StreamErrorResponse(ErrorResponse):
    retry_after_seconds: int | None = Field(default=None, ge=0)


class HealthResponse(WireModel):
    status: Literal['ok']


ERROR_RESPONSES = {status: {'model': ErrorResponse} for status in
                   (401, 403, 409, 410, 422, 429, 499, 500, 502, 503, 504)}


def request_trace(request):
    if not hasattr(request.state, 'trace_id'):
        request.state.trace_id = uuid4().hex
    return request.state.trace_id

