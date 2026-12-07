import asyncio
import base64
import json
import logging
import os
import re
import sqlite3
import sys

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from hw3.contracts import ROOT, ContractError
from hw3.note_authorization import Authorization, DispatchEnvelope, NotePayload, PolicyError
from hw3.note_contracts import NAMES, VERSION, failure, schema, validate
from hw3.note_store import NoteStore

META_KEY = 'hw3.note-authorization'


def create_server(store, *, principal, campaign, key, after_commit=None):
    server = Server('hw3-session-notes', version=VERSION)

    @server.list_tools()
    async def list_tools():
        return [types.Tool(
            name=name,
            description=(ROOT / ('prompts/hw3/save_preview_v4.txt' if name == 'save_session_note'
                                else f'prompts/hw3/tools/v3/{name}.txt')).read_text(encoding='utf-8'),
            inputSchema=schema(name, 'input'), outputSchema=schema(name, 'output'),
            annotations=types.ToolAnnotations(readOnlyHint=name == 'get_session_note',
                                              destructiveHint=False, idempotentHint=True,
                                              openWorldHint=False)) for name in NAMES]

    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        try:
            if name not in NAMES:
                raise PolicyError('UNKNOWN_TOOL')
            validate(name, 'input', arguments)
            if arguments['campaign'] != campaign:
                raise PolicyError('ACCESS_DENIED')
            if name == 'get_session_note':
                result = store.read(arguments, campaign)
            else:
                meta = server.request_context.meta
                data = meta.model_dump().get(META_KEY) if meta else None
                if (type(data) is not dict or set(data) != {'operation_id', 'proof'}
                        or type(data['operation_id']) is not str
                        or not re.fullmatch('[a-f0-9]{32}', data['operation_id'])
                        or type(data['proof']) is not str or len(data['proof']) > 4096):
                    raise PolicyError('INVALID_AUTHORIZATION')
                envelope = DispatchEnvelope(data['operation_id'], NotePayload(**arguments), Authorization(data['proof']))
                result = store.create(envelope, principal=principal, campaign=campaign, key=key)
                if result['status'] == 'committed' and after_commit is not None:
                    after_commit()
        except ContractError as error:
            result = failure('INPUT_TOO_LARGE' if str(error) == 'INPUT_TOO_LARGE' else 'INVALID_INPUT')
        except PolicyError as error:
            result = failure(str(error))
        except sqlite3.Error:
            result = failure('STORAGE_UNAVAILABLE')
        except Exception:
            print('session note request failed', file=sys.stderr)
            result = failure('STORAGE_UNAVAILABLE')
        if name in NAMES:
            try:
                validate(name, 'output', result)
            except (ValueError, TypeError):
                result = failure('INVALID_OUTPUT')
        return types.CallToolResult(
            content=[types.TextContent(type='text', text=json.dumps(result, ensure_ascii=False))],
            structuredContent=result, isError=result['status'] == 'error')

    return server


async def main():
    # Only the trusted launcher supplies these; none is accepted as a tool argument.
    config = json.loads(os.environ.pop('HW3_NOTES_LAUNCH'))
    key = base64.b64decode(config.pop('key'), validate=True)
    if (len(key) < 32 or type(config['principal']) is not str or not config['principal']
            or len(config['principal']) > 128 or config['campaign'] not in ('A', 'B')):
        raise ValueError('Invalid trusted launch configuration')
    store = NoteStore(config['database'])
    fault = config.get('FAULTS')
    if fault not in (None, 'disconnect_after_commit'):
        raise ValueError('Invalid FAULTS flag')
    server = create_server(store, principal=config['principal'], campaign=config['campaign'], key=key,
                           after_commit=(lambda: os._exit(86)) if fault else None)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == '__main__':
    # SDK DEBUG/exception logs can contain wire messages. Never enable them here.
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(main())
    except Exception:
        print('session notes server stopped: invalid setup or transport failure', file=sys.stderr)
        raise SystemExit(1)
