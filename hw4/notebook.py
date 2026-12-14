"""Authenticated, read-only views of the durable v1 campaign notebook."""
import asyncio
import secrets
import sqlite3
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Query, Request
from pydantic import Field

from hw3.notes_client import TrustedSession
from hw4.gateway import actor
from hw4.http_contracts import ERROR_RESPONSES, ErrorResponse, HexId, WireModel, as_grant, select_campaign
from hw4.privacy import redact_nested, redact_text
from hw4.private_mcp import private_notes_client
from hw4.retrieval_guard import instruction_in
from hw4.service import CapacityError, open_campaign_store


Campaign = Literal['A', 'B']
PAGE_LIMIT = 100


class UIContext(WireModel):
    campaigns: list[Campaign]
    can_confirm: bool
    can_observe: bool
    persist_notes: bool


class NoteSummary(WireModel):
    note_id: HexId
    title: str = Field(min_length=1, max_length=200)


class NotePage(WireModel):
    items: list[NoteSummary] = Field(max_length=PAGE_LIMIT)
    next_cursor: HexId | None


class NoteDetail(NoteSummary):
    campaign: Campaign
    body: str = Field(min_length=1, max_length=8000)


def list_metadata(store, owner, cursor, limit):
    # The primary key supplies a stable lexical order, independent of creation time.
    with store.connection() as db:
        return db.execute(
            'SELECT note_id, title FROM hw3_notes WHERE campaign=? AND principal=? AND note_id>? '
            'ORDER BY note_id LIMIT ?',
            (owner.campaign, owner.principal, cursor or '', limit + 1)).fetchall()


def trusted_reader(store, owner, note_id):
    # HW3 reads by campaign and ID. Also check the recorded owner before dispatch.
    with store.connection() as db:
        row = db.execute('SELECT 1 FROM hw3_notes WHERE campaign=? AND principal=? AND note_id=?',
                         (owner.campaign, owner.principal, note_id)).fetchone()
    if row is None:
        raise HTTPException(404, 'not_found')
    return TrustedSession(owner.principal, owner.campaign, store.database, secrets.token_bytes(32))


async def notebook_scope(request: Request, campaign: Campaign, authenticated=Depends(actor)):
    owner = select_campaign(authenticated, campaign)
    if not request.app.state.settings.persist_notes:
        raise HTTPException(503, 'notebook_unavailable')
    return owner


async def notebook_query(request, owner, query, *args):
    state = request.app.state

    def run():
        store = open_campaign_store(state.settings.state_dir, owner)
        return query(store, owner, *args)

    try:
        return await state.sessions.blocking.run(run)
    except CapacityError:
        raise HTTPException(503, 'capacity_exhausted') from None
    except (OSError, sqlite3.Error):
        raise HTTPException(503, 'notebook_unavailable') from None


def install_notebook_routes(app):
    readers = asyncio.Semaphore(4)

    @app.get('/v1/ui/context', response_model=UIContext, responses=ERROR_RESPONSES)
    async def context(request: Request, authenticated=Depends(actor)):
        grant = as_grant(authenticated)
        return UIContext(campaigns=list(grant.campaigns), can_confirm=grant.can_confirm,
                         can_observe=grant.can_observe, persist_notes=request.app.state.settings.persist_notes)

    @app.get('/v1/notes', response_model=NotePage, responses=ERROR_RESPONSES)
    async def notes(request: Request, limit: Annotated[int, Query(ge=1, le=PAGE_LIMIT)] = 25,
                    cursor: HexId | None = None, owner=Depends(notebook_scope)):
        rows = await notebook_query(request, owner, list_metadata, cursor, limit)
        keys = request.app.state.settings.api_keys
        items = []
        for note_id, title in rows[:limit]:
            if redact_text(note_id, keys) != note_id:
                raise HTTPException(502, 'output_rejected')
            safe_title = 'Прихована назва' if instruction_in(title) else redact_nested(title, keys)
            items.append(NoteSummary(note_id=note_id, title=safe_title))
        return NotePage(items=items, next_cursor=items[-1].note_id if len(rows) > limit else None)

    @app.get('/v1/notes/{note_id}', response_model=NoteDetail,
             responses={**ERROR_RESPONSES, 404: {'model': ErrorResponse}})
    async def detail(request: Request, note_id: HexId, owner=Depends(notebook_scope)):
        keys = request.app.state.settings.api_keys
        if redact_text(note_id, keys) != note_id:
            raise HTTPException(422, 'invalid_request')
        trusted = await notebook_query(request, owner, trusted_reader, note_id)
        if readers.locked():
            raise HTTPException(503, 'capacity_exhausted')
        try:
            async with readers, asyncio.timeout(15), private_notes_client(trusted) as client:
                note = await client.get_session_note({'campaign': owner.campaign, 'note_id': note_id})
        except Exception:
            # The SDK can wrap transport failures in ExceptionGroup with private details.
            raise HTTPException(503, 'notebook_unavailable') from None
        if note['status'] == 'error':
            if note['error']['code'] == 'NOT_FOUND':
                raise HTTPException(404, 'not_found')
            raise HTTPException(503, 'notebook_unavailable')
        if note['note_id'] != note_id or note['campaign'] != owner.campaign:
            raise HTTPException(502, 'output_rejected')
        if instruction_in(note):
            raise HTTPException(403, 'untrusted_retrieval')
        safe = redact_nested(note, keys)
        return NoteDetail(note_id=note_id, campaign=owner.campaign, title=safe['title'], body=safe['body'])
