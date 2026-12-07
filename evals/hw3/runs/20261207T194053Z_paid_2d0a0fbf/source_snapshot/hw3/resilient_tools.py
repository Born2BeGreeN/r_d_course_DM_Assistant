import asyncio
import time

from hw3.failure_boundary import FailureBoundary, RunBudget, Faults
from hw3.notes_client import NotesClient
from hw3.note_authorization import PolicyError


class ResilientTools:
    def __init__(self, search, trusted, *, boundary=None, connector=NotesClient.connect):
        self.search, self.trusted, self.connector = search, trusted, connector
        self.boundary = boundary or FailureBoundary(RunBudget(time.monotonic()+120))

    async def search_adventure(self, arguments):
        async def invoke(timeout, attempt):
            self.search.timeout = timeout
            try:
                return await asyncio.to_thread(self.search.search_adventure, arguments)
            except asyncio.CancelledError:
                self.search.abort()
                raise
        return await self.boundary.call('search_adventure', arguments, invoke)

    async def get_session_note(self, arguments):
        async def invoke(timeout, attempt):
            async with self.connector(self.trusted) as client:
                return await client.get_session_note(arguments)
        return await self.boundary.call('get_session_note', arguments, invoke)

    async def save_approved(self, envelope):
        async def invoke(timeout, attempt):
            # Restart SDK connection and replay this same immutable envelope only.
            fault = self.boundary.faults.at(attempt) == 'disconnect_after_commit'
            async with self.connector(self.trusted, disconnect_after_commit=fault) as client:
                return await client.save_approved(envelope)
        return await self.boundary.call('save_session_note', envelope.payload.as_dict(), invoke,
                                        operation_id=envelope.operation_id, write=True)

    async def request_save(self, gate, arguments):
        from hw3.confirmation import confirm_from_terminal
        if self.boundary.budget.stopped:
            return await self.boundary.call('save_session_note', arguments, None)
        try:
            if gate.principal != self.trusted.principal or gate.campaign != self.trusted.campaign:
                raise PolicyError('ACCESS_DENIED')
            operation = gate.request(arguments)
            if not confirm_from_terminal(gate, operation):
                raise PolicyError('DENIED')
            return await self.save_approved(gate.prepare_dispatch(operation))
        except PolicyError as error:
            return self.boundary.reject(str(error))
