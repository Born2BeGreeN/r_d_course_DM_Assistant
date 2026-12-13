"""Run the production guarded HW2 search and HW3 notebook MCP clients without a model."""
import asyncio
import json
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory

from hw3.notes_client import TrustedSession
from hw4.private_mcp import private_notes_client
from hw4.service import OwnedSearchAdventure


async def probe():
    search = OwnedSearchAdventure()
    document_id = "dm_redwater_nell_vey"
    try:
        result = search.search_adventure({"query": "Nell Vey ferry ledger", "filters": {"document_id": document_id}})
        if (result.get("status") != "ok" or not result["results"]
                or any(row["document_id"] != document_id for row in result["results"])):
            raise RuntimeError("Guarded HW2 subprocess returned no verified public result")
        hits = len(result["results"])
    finally:
        search.close()
    with TemporaryDirectory(prefix="hw4-readiness-") as temp:
        session = TrustedSession("readiness", "A", Path(temp) / "synthetic.sqlite3", secrets.token_bytes(32))
        async with private_notes_client(session) as notes:
            reply = await notes.get_session_note({"campaign": "A", "note_id": "0" * 32})
            if reply.get("status") != "error" or reply["error"]["code"] != "NOT_FOUND":
                raise RuntimeError("Unexpected notebook MCP read on an empty synthetic store")
            tool_count = len(notes.advertised)
    print(json.dumps({"component": "subprocess_readiness", "status": "ok", "public_search_hits": hits,
                      "mcp_tools": tool_count, "synthetic_note_lookup": "NOT_FOUND"}), flush=True)


if __name__ == "__main__":
    asyncio.run(probe())
