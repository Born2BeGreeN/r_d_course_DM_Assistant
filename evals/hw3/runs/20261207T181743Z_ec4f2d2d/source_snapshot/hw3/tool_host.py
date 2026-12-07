import asyncio
from contextlib import asynccontextmanager

from hw3.agent import native_tools
from hw3.notes_client import NotesClient
from hw3.note_authorization import PolicyError
from hw3.search_adventure import SearchAdventure
from hw3.resilient_tools import ResilientTools


class ToolHost:
    def __init__(self, search, notes, gate, *, boundary=None):
        self.search, self.notes, self.gate = search, notes, gate
        self.resilient = ResilientTools(search, notes.trusted, boundary=boundary)

    @classmethod
    @asynccontextmanager
    async def connect(cls, trusted_session, gate):
        # The native HW2 worker owns its locked environment and is never an MCP tool.
        with SearchAdventure() as search:
            async with NotesClient.connect(trusted_session) as notes:
                yield cls(search, notes, gate)

    def model_tools(self):
        return native_tools('v2') + self.notes.model_tools()

    async def invoke(self, name, arguments):
        if name == 'search_adventure':
            return await self.resilient.search_adventure(arguments)
        if name == 'get_session_note':
            return await self.resilient.get_session_note(arguments)
        if name == 'save_session_note':
            return await self.resilient.request_save(self.gate, arguments)
        return self.resilient.boundary.reject('UNKNOWN_TOOL')
