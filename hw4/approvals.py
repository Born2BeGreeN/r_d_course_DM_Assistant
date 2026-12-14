"""Private HTTP note approvals. Only the authenticated human route can dispatch."""
import asyncio
from dataclasses import dataclass, field
import hmac
import json
import secrets
import sqlite3
import time
from typing import Annotated, Literal
import uuid

from fastapi import Depends, HTTPException, Path, Query, Request, Response
from pydantic import Field, model_validator

from hw3.failure_boundary import Category, FailureBoundary, RunBudget
from hw3.note_contracts import validate as validate_note
from hw3.note_authorization import (
    ACTION, AUDIENCE, MAX_TTL, DispatchEnvelope, NotePayload, PolicyError,
    payload_hash, sign_authorization, validate_payload,
)
from hw3.resilient_tools import ResilientTools
from hw3.runtime_agent import DEFAULT_LIMITS
from hw4.http_contracts import ERROR_RESPONSES, HexId, SessionId, WireModel
from hw4.observability import emit_span
from hw4.private_mcp import private_notes_client
from hw4.privacy import instruction_like, redact_nested
from hw4.service import CapacityError


class PreviewReady(RuntimeError):
    """Stop the campaign model turn immediately after staging a proposal."""


class ApprovalError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


class NotePreviewPayload(WireModel):
    campaign: Literal['A', 'B']
    title: str = Field(min_length=1, max_length=200, repr=False)
    body: str = Field(min_length=1, max_length=8000, repr=False)

    @model_validator(mode='after')
    def check_contract(self):
        validate_payload({'campaign': self.campaign, 'title': self.title, 'body': self.body})
        return self


class ManualProposal(NotePreviewPayload):
    session_id: SessionId


class ProposalAccepted(WireModel):
    status: Literal['pending_approval'] = 'pending_approval'
    operation_id: HexId
    trace_id: HexId


PreviewToken = Annotated[str, Field(pattern=r'^[a-f0-9]{48}$')]


class ApprovalPreview(WireModel):
    operation_id: HexId
    payload: NotePreviewPayload
    expires_at: int
    preview_token: PreviewToken = Field(repr=False)


class PreviewList(WireModel):
    previews: list[ApprovalPreview]


class HumanDecision(WireModel):
    session_id: SessionId
    campaign: Literal['A', 'B']
    payload: NotePreviewPayload
    preview_token: PreviewToken = Field(repr=False)


class DecisionResult(WireModel):
    operation_id: HexId
    status: Literal['committed', 'cancelled']
    note_id: HexId | None = None


@dataclass
class Proposal:
    payload: NotePayload = field(repr=False)
    expires_at: int
    token: str = field(default_factory=lambda: secrets.token_hex(24), repr=False)
    state: str = 'pending'


class ApprovalBook:
    """Owned by one campaign session. All callers hold that session's lock."""
    def __init__(self, trusted, store, session_id, blocking, *, clock=time.time):
        self.trusted = trusted
        self.store = store
        self.session_id = session_id
        self.blocking = blocking
        self.clock = clock
        self.proposals = {}

    def propose(self, arguments) -> str:
        try:
            validate_payload(arguments)
            if any(instruction_like(arguments[name]) for name in ('title', 'body')):
                raise ApprovalError(403, 'approval_denied')
            arguments = redact_nested(arguments)
            validate_payload(arguments)
        except (ValueError, TypeError, KeyError):
            raise ApprovalError(422, 'invalid_request') from None
        if arguments['campaign'] != self.trusted.campaign:
            raise ApprovalError(403, 'approval_denied')
        now = int(self.clock())
        self.proposals = {k: p for k, p in self.proposals.items() if now < p.expires_at}
        if len(self.proposals) >= 32:
            raise ApprovalError(503, 'capacity_exhausted')
        operation = uuid.uuid4().hex
        self.proposals[operation] = Proposal(NotePayload(**arguments), now + MAX_TTL)
        return operation

    def previews(self):
        now = self.clock()
        return PreviewList(previews=[
            ApprovalPreview(operation_id=op, payload=p.payload.as_dict(),
                            expires_at=p.expires_at, preview_token=p.token)
            for op, p in self.proposals.items() if p.state == 'pending' and now < p.expires_at
        ])

    async def decide(self, principal, operation, decision, action):
        proposal = self.proposals.get(operation)
        if (not proposal or principal.principal != self.trusted.principal
                or principal.campaign != self.trusted.campaign
                or decision.campaign != self.trusted.campaign or decision.session_id != self.session_id
                or not hmac.compare_digest(decision.preview_token, proposal.token)):
            raise ApprovalError(403, 'approval_denied')
        if self.clock() >= proposal.expires_at:
            raise ApprovalError(410, 'approval_expired')
        if proposal.payload.as_dict() != decision.payload.model_dump():
            raise ApprovalError(409, 'approval_conflict')
        if action == 'cancel':
            if proposal.state not in ('pending', 'cancelled'):
                raise ApprovalError(409, 'approval_conflict')
            proposal.state = 'cancelled'
            return DecisionResult(operation_id=operation, status='cancelled')
        elif action == 'confirm' and proposal.state != 'cancelled':
            return await self.commit(operation, proposal)
        else:
            raise ApprovalError(409, 'approval_conflict')

    def _durable_receipt(self, operation, digest):
        # An acknowledgement can be lost after the child commits. Read just
        # this principal's exact operation from the same session database.
        with self.store.connection() as db:
            row = db.execute(
                'SELECT receipt FROM hw3_receipts WHERE campaign=? AND principal=? AND operation_id=? AND payload_hash=?',
                (self.trusted.campaign, self.trusted.principal, operation, digest)).fetchone()
        return validate_note('save_session_note', 'output', json.loads(row[0])) if row else None

    async def commit(self, operation, proposal):
        trusted = self.trusted
        digest = payload_hash(proposal.payload.as_dict())
        claims = {'version': '1', 'audience': AUDIENCE, 'action': ACTION,
                  'principal': trusted.principal, 'campaign': trusted.campaign,
                  'operation_id': operation, 'payload_sha256': digest, 'revision': 1,
                  'issued_at': int(self.clock()), 'expires_at': proposal.expires_at}
        envelope = DispatchEnvelope(operation, proposal.payload, sign_authorization(claims, trusted.signing_key))
        try:
            if proposal.state == 'pending':
                await self.blocking.run(self.store.grant, trusted.campaign, operation, trusted.principal,
                                        {'state': 'approved', 'revision': 1, 'payload_sha256': digest,
                                         'expires_at': proposal.expires_at}, finish_on_cancel=True)
                proposal.state = 'approved'
            # The independently scoped HW3 MCP child checks the proof, durable
            # grant, payload and expiry inside the same transaction as the receipt.
            seconds = min(DEFAULT_LIMITS['per_call'], proposal.expires_at - self.clock())
            if seconds <= 0:
                raise ApprovalError(410, 'approval_expired')
            budget = RunBudget(time.monotonic() + seconds, max_attempts=1 + DEFAULT_LIMITS['retries'])
            boundary = FailureBoundary(budget, per_call=seconds, retries=DEFAULT_LIMITS['retries'])
            dispatcher = ResilientTools(None, trusted, boundary=boundary, connector=private_notes_client)
            start = time.perf_counter()
            tool_outcome = 'failed'
            try:
                outcome = await dispatcher.save_approved(envelope)
                if outcome.final_outcome == 'unknown_write':
                    tool_outcome = 'unknown_write'
                elif not outcome.category:
                    tool_outcome = 'ok'
            finally:
                emit_span('tool', tool_outcome, (time.perf_counter() - start) * 1000, tool='save_session_note')
            if outcome.final_outcome == 'unknown_write':
                try:
                    receipt = await self.blocking.run(self._durable_receipt, operation, digest, finish_on_cancel=True)
                except (sqlite3.Error, ValueError, TypeError):
                    receipt = None
                if not receipt:
                    raise ApprovalError(503, 'unknown_write')
            else:
                if self.clock() >= proposal.expires_at and not outcome.data:
                    raise ApprovalError(410, 'approval_expired')
                if outcome.category == Category.DENIED:
                    raise ApprovalError(403, 'approval_denied')
                if outcome.category == Category.CONFLICT:
                    raise ApprovalError(409, 'approval_conflict')
                if outcome.category or not outcome.data:
                    raise ApprovalError(503, 'approval_unavailable')
                receipt = outcome.data
        except PolicyError as error:
            if str(error) == 'AUTHORIZATION_EXPIRED' or self.clock() >= proposal.expires_at:
                raise ApprovalError(410, 'approval_expired') from None
            raise ApprovalError(409, 'approval_conflict') from None
        except (sqlite3.Error, ValueError):
            raise ApprovalError(503, 'approval_unavailable') from None
        if (receipt.get('status') != 'committed' or receipt.get('operation_id') != operation
                or receipt.get('campaign') != trusted.campaign or receipt.get('principal') != trusted.principal
                or receipt.get('payload_sha256') != digest):
            raise ApprovalError(503, 'unknown_write')
        proposal.state = 'committed'
        return DecisionResult(operation_id=operation, status='committed', note_id=receipt['note_id'])


def approval_book(runtime):
    """Return the live session's book while the caller holds its lock."""
    book = getattr(runtime, 'http_approvals', None)
    if book is None:
        book = runtime.http_approvals = ApprovalBook(runtime.trusted, runtime.store, runtime.session, runtime.blocking)
    return book


def stage_preview(runtime, arguments, boundary):
    budget = boundary.budget
    if budget.stopped or budget.clock() >= budget.deadline or budget.attempts >= budget.max_attempts:
        budget.stopped = True
        raise ApprovalError(403, 'approval_denied')
    budget.attempts += 1
    approval_book(runtime).propose(arguments)


def install_approval_routes(app, authenticate, select_campaign):
    @app.get('/v1/approvals', response_model=PreviewList, responses=ERROR_RESPONSES)
    async def list_previews(request: Request, response: Response, campaign: Literal['A', 'B'],
                            session_id: Annotated[SessionId, Query()], actor=Depends(authenticate)):
        principal = select_campaign(actor, campaign, require_confirm=True)
        response.headers['Cache-Control'] = 'private, no-store'
        try:
            async with request.app.state.sessions.campaign_entry(principal, session_id, create=False) as entry:
                book = getattr(entry.runtime, 'http_approvals', None)
                return book.previews() if book else PreviewList(previews=[])
        except PermissionError:
            raise HTTPException(403, 'approval_denied') from None
        except CapacityError:
            raise HTTPException(503, 'capacity_exhausted') from None

    def decision_endpoint(action):
        async def decide(operation_id: Annotated[str, Path(pattern=r'^[a-f0-9]{32}$')],
                         body: HumanDecision, request: Request, response: Response, actor=Depends(authenticate)):
            principal = select_campaign(actor, body.campaign, require_confirm=True)
            response.headers['Cache-Control'] = 'private, no-store'
            try:
                async with request.app.state.sessions.campaign_entry(principal, body.session_id, create=False) as entry:
                    book = getattr(entry.runtime, 'http_approvals', None)
                    if book is None:
                        raise ApprovalError(403, 'approval_denied')
                    # Keep this session's lock until the bounded, authorized MCP
                    # operation returns, even if the HTTP connection goes away.
                    task = asyncio.create_task(book.decide(principal, operation_id, body, action))
                    try:
                        return await asyncio.shield(task)
                    except asyncio.CancelledError:
                        while not task.done():
                            try:
                                await asyncio.shield(task)
                            except asyncio.CancelledError:
                                continue
                            except Exception:
                                break
                        if not task.cancelled():
                            task.exception()
                        raise
            except PermissionError:
                raise HTTPException(403, 'approval_denied') from None
            except ApprovalError as error:
                raise HTTPException(error.status, error.code) from None
            except CapacityError:
                raise HTTPException(503, 'capacity_exhausted') from None
        return decide

    for action in ('confirm', 'cancel'):
        app.add_api_route('/v1/approvals/{operation_id}/' + action, decision_endpoint(action),
                          name=action + '_approval', methods=['POST'], response_model=DecisionResult,
                          response_model_exclude_none=True, responses=ERROR_RESPONSES)
