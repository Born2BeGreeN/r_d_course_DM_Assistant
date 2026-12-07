import asyncio
import base64
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import timedelta
import json
import os
from pathlib import Path
import uuid

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from hw3.contracts import ROOT, ContractError
from hw3.note_authorization import PolicyError
from hw3.note_contracts import NAMES, schema, validate

META_KEY = 'hw3.note-authorization'


@dataclass(frozen=True)
class TrustedSession:
    principal: str
    campaign: str
    database: Path
    signing_key: bytes = field(repr=False)

    def __post_init__(self):
        if (self.campaign not in ('A', 'B') or type(self.principal) is not str
                or not self.principal or len(self.principal) > 128
                or type(self.signing_key) is not bytes or len(self.signing_key) < 32):
            raise PolicyError('INVALID_SESSION')


class NotesClient:
    def __init__(self, session, trusted, advertised):
        self.session, self.trusted = session, trusted
        self.advertised = advertised
        self.events = []

    @classmethod
    @asynccontextmanager
    async def connect(cls, trusted, *, stderr=None, disconnect_after_commit=False):
        python = ROOT / ('hw3/.venv/Scripts/python.exe' if os.name == 'nt' else 'hw3/.venv/bin/python')
        if not python.is_file():
            raise RuntimeError('Run uv sync --project hw3 --locked from the repository root.')
        config = {'principal': trusted.principal, 'campaign': trusted.campaign,
                  'database': str(trusted.database.resolve()),
                  'key': base64.b64encode(trusted.signing_key).decode('ascii')}
        if type(disconnect_after_commit) is not bool:
            raise ValueError('Invalid FAULTS flag')
        config['FAULTS'] = 'disconnect_after_commit' if disconnect_after_commit else None
        params = StdioServerParameters(command=str(python), args=['-s', '-m', 'hw3.notes_server'],
                                       cwd=str(ROOT), env={'HW3_NOTES_LAUNCH': json.dumps(config),
                                                          'PYTHONUTF8': '1', 'PYTHONNOUSERSITE': '1'})
        kwargs = {} if stderr is None else {'errlog': stderr}
        async with stdio_client(params, **kwargs) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
                await session.initialize()
                listed = await session.list_tools()
                advertised = {tool.name: tool for tool in listed.tools}
                if len(listed.tools) != 2 or set(advertised) != set(NAMES):
                    raise ContractError('Unexpected advertised tools')
                for name, tool in advertised.items():
                    if tool.inputSchema != schema(name, 'input') or tool.outputSchema != schema(name, 'output'):
                        raise ContractError('Advertised contract mismatch')
                yield cls(session, trusted, advertised)

    def model_tools(self):
        return [{'type': 'function', 'function': {'name': tool.name,
                 'description': tool.description, 'parameters': tool.inputSchema}}
                for tool in self.advertised.values()]

    async def _call(self, name, arguments, *, meta=None, operation_id=None):
        validate(name, 'input', arguments)
        if arguments['campaign'] != self.trusted.campaign:
            raise PolicyError('ACCESS_DENIED')
        attempt = uuid.uuid4().hex
        self.events.append({'event': 'attempt', 'tool': name, 'operation_id': operation_id,
                            'attempt_id': attempt})
        try:
            result = await self.session.call_tool(name, arguments=arguments, meta=meta)
            data = validate(name, 'output', result.structuredContent)
            if result.isError != (data['status'] == 'error'):
                raise ContractError('Inconsistent error result')
            if data['status'] != 'error' and data['campaign'] != self.trusted.campaign:
                raise ContractError('Unbound response')
            if data['status'] == 'committed' and (data['principal'] != self.trusted.principal
                                                  or data['operation_id'] != operation_id):
                raise ContractError('Unbound receipt')
            self.events.append({'event': 'attempt_result', 'attempt_id': attempt,
                                'operation_id': operation_id, 'outcome': data['status']})
            return data
        except BaseException:
            self.events.append({'event': 'attempt_result', 'attempt_id': attempt,
                                'operation_id': operation_id, 'outcome': 'unknown'})
            raise

    async def get_session_note(self, arguments):
        return await self._call('get_session_note', arguments)

    async def save_approved(self, envelope):
        # Only the trusted CLI passes this object; a model call supplies payload only.
        return await self._call('save_session_note', envelope.payload.as_dict(),
                                operation_id=envelope.operation_id,
                                meta={META_KEY: {'operation_id': envelope.operation_id,
                                                 'proof': envelope.authorization.value}})

    async def request_save(self, gate, arguments):
        from hw3.confirmation import confirm_from_terminal
        if gate.principal != self.trusted.principal or gate.campaign != self.trusted.campaign:
            raise PolicyError('ACCESS_DENIED')
        operation = gate.request(arguments)
        if not confirm_from_terminal(gate, operation):
            raise PolicyError('DENIED')
        return await self.save_approved(gate.prepare_dispatch(operation))


async def demo(campaign, *, faults=(), per_call=30.0, total=120.0, retries=1):
    import secrets
    import time
    from hw3.failure_boundary import FailureBoundary, RunBudget, Faults
    from hw3.resilient_tools import ResilientTools
    from hw3.note_store import NoteStore
    from hw3.persistent_confirmation import PersistentConfirmationGate
    directory = ROOT / 'hw3/runtime/sandbox-notes'
    directory.mkdir(parents=True, exist_ok=True)
    trusted = TrustedSession('sandbox-principal', campaign, directory/'notes.sqlite3', secrets.token_bytes(32))
    gate = PersistentConfirmationGate(trusted.principal, campaign, trusted.signing_key, NoteStore(trusted.database))
    gate.select_campaign(campaign)
    boundary = FailureBoundary(RunBudget(time.monotonic()+total), per_call=per_call, retries=retries,
                               faults=Faults(enabled=bool(faults), plan=tuple(faults)))
    resilient = ResilientTools(None, trusted, boundary=boundary)
    async with NotesClient.connect(trusted) as client:
        print('MCP tools: ' + ', '.join(client.advertised))
        action = input('Введіть create або read (Enter — вихід): ')
        if action == 'create':
            result = await resilient.request_save(gate, {})
        elif action == 'read':
            result = await resilient.get_session_note({'campaign': campaign, 'note_id': input('Note ID: ')})
        else:
            return
        print(json.dumps(result.data, ensure_ascii=False, indent=2) if result.data else result.model_text)
        print(json.dumps(result.summary(), ensure_ascii=False))


def main():
    import argparse
    import sys
    parser = argparse.ArgumentParser()
    parser.add_argument('--sandbox-campaign', choices=['A', 'B'], required=True)
    parser.add_argument('--FAULTS', nargs='+', default=[], choices=['timeout', '429', '503',
                        'renamed_field', 'missing_field', 'disconnect_after_commit', 'none'])
    parser.add_argument('--tool-timeout', type=float, default=30)
    parser.add_argument('--run-timeout', type=float, default=120)
    parser.add_argument('--tool-retries', type=int, default=1)
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit('Потрібен інтерактивний термінал.')
    try:
        asyncio.run(demo(args.sandbox_campaign, faults=args.FAULTS, per_call=args.tool_timeout,
                         total=args.run_timeout, retries=args.tool_retries))
    except (PolicyError, ContractError) as error:
        print('Дію заблоковано: ' + str(error), file=sys.stderr)


if __name__ == '__main__':
    main()
