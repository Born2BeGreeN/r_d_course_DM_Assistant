"""Scoped HW3 notebook connection for the HTTP gateway."""
from contextlib import asynccontextmanager
import os

from hw3.notes_client import NotesClient


@asynccontextmanager
async def private_notes_client(trusted, **kwargs):
    # The notebook child has its own logging configuration and OS-level stderr.
    with open(os.devnull, 'w', encoding='utf8') as sink:
        async with NotesClient.connect(trusted, stderr=sink, **kwargs) as client:
            yield client
