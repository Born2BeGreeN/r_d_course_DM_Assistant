"""Offline v1 lifecycle checks using real SQLite and the signed stdio MCP child."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from hw4.api import Settings, create_app
from hw4.http_contracts import Grant
from hw4.service import Principal, open_campaign_store
from hw4.tests.fake_redis import use_fake_controls
from hw4.tests.test_public_policy import Native
from hw4.tests.test_v1 import ALICE, BOB, HUMAN, PUBLIC, QUESTION, Model


OWNER = Principal('alice', 'A')
HUMAN_HEADERS = {'X-API-Key': HUMAN}


def receipts(store):
    with store.connection() as db:
        return [json.loads(row[0]) for row in db.execute('SELECT receipt FROM hw3_receipts')]


class PersistentNotesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    @asynccontextmanager
    async def gateway(self, *, owner_key=ALICE, persist=True):
        keys = {owner_key: Grant('alice', ('A', 'B')), HUMAN: Grant('alice', ('A',), can_confirm=True),
                BOB: Principal('bob', 'A'), PUBLIC: Grant('public')}
        settings = Settings(keys, state_dir=self.root, persist_notes=persist)
        self.model = Model()
        app = create_app(settings, model_factory=lambda _: self.model, search_factory=Native)
        use_fake_controls(app)
        async with app.router.lifespan_context(app):
            self.sessions = app.state.sessions
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                self.client = client
                yield

    async def ask(self, session, *, key=ALICE, campaign='A', write=False):
        self.model.write = write
        body = {**QUESTION, 'mode': 'campaign', 'campaign': campaign, 'session_id': session}
        reply = await self.client.post('/v1/ask', json=body, headers={'X-API-Key': key})
        self.assertEqual(200, reply.status_code)
        if write:
            self.assertEqual('pending_approval', reply.json()['status'])
        return json.loads(self.model.calls[-1].messages[1]['content'])['notebook_ids']

    async def previews(self, session):
        reply = await self.client.get('/v1/approvals', params={'session_id': session, 'campaign': 'A'},
                                      headers=HUMAN_HEADERS)
        self.assertEqual(200, reply.status_code)
        return reply.json()['previews']

    async def confirm(self, session, preview):
        body = {'session_id': session, 'campaign': 'A', 'payload': preview['payload'],
                'preview_token': preview['preview_token']}
        return await self.client.post('/v1/approvals/' + preview['operation_id'] + '/confirm',
                                      json=body, headers=HUMAN_HEADERS)

    async def read_note(self, principal, session, note_id):
        async with self.sessions.campaign_entry(principal, session, create=False) as entry:
            return await entry.runtime.note_read({'campaign': principal.campaign, 'note_id': note_id})

    async def test_commit_survives_expiry_restart_and_key_rotation_with_private_scope(self):
        async with self.gateway():
            self.assertEqual([], await self.ask('first', write=True))
            preview, = await self.previews('first')
            confirmed = await self.confirm('first', preview)
            self.assertEqual(200, confirmed.status_code)
            self.assertEqual('committed', confirmed.json()['status'])
            note_id = confirmed.json()['note_id']
            entry, = self.sessions.entries.values()
            original = entry.runtime.trusted
            entry.touched -= self.sessions.ttl + 1
            await self.sessions.reap()
            self.assertFalse(self.sessions.entries)
            self.assertTrue(original.database.is_file())
            self.assertEqual([note_id], await self.ask('next'))
            note = await self.read_note(OWNER, 'next', note_id)
            self.assertEqual(preview['payload']['body'], note['body'])
            previous, = self.sessions.entries.values()
            previous_key = previous.runtime.trusted.signing_key
            await self.ask('next', write=True)
            pending, = await self.previews('next')

        rotated = 'r' * 24
        async with self.gateway(owner_key=rotated):
            headers = {'X-API-Key': rotated}
            page = await self.client.get('/v1/notes', params={'campaign': 'A'}, headers=headers)
            self.assertEqual({'items': [{'note_id': note_id, 'title': preview['payload']['title']}],
                              'next_cursor': None}, page.json())
            detail = await self.client.get('/v1/notes/' + note_id, params={'campaign': 'A'}, headers=headers)
            self.assertEqual({'note_id': note_id, **preview['payload']}, detail.json())
            self.assertFalse(self.model.calls)
            self.assertFalse(self.sessions.entries)
            self.assertEqual([note_id], await self.ask('next', key=rotated))
            restarted, = self.sessions.entries.values()
            self.assertTrue(restarted.runtime.trusted.signing_key != previous_key)
            self.assertNotIn('untrusted_private_memory', json.dumps(self.model.calls[0].messages))
            self.assertEqual([], await self.previews('next'))
            self.assertEqual(403, (await self.confirm('next', pending)).status_code)
            self.assertEqual(preview['payload']['body'], (await self.read_note(OWNER, 'next', note_id))['body'])
            store = await self.sessions.blocking.run(open_campaign_store, self.root, OWNER)
            self.assertEqual(original.database, store.database)
            receipt, = await self.sessions.blocking.run(receipts, store)
            self.assertEqual((note_id, preview['operation_id'], 'alice', 'A'),
                             (receipt['note_id'], receipt['operation_id'], receipt['principal'], receipt['campaign']))

            for key, principal, session in [(BOB, Principal('bob', 'A'), 'other'),
                                            (rotated, Principal('alice', 'B'), 'b')]:
                self.assertEqual([], await self.ask(session, key=key, campaign=principal.campaign))
                missing = await self.read_note(principal, session, note_id)
                self.assertEqual('NOT_FOUND', missing['error']['code'])
                other = await self.sessions.blocking.run(open_campaign_store, self.root, principal)
                self.assertEqual([], await self.sessions.blocking.run(receipts, other))

            with patch('hw4.service.open_campaign_store', side_effect=AssertionError('private access')):
                response = await self.client.post('/v1/ask', json=QUESTION, headers={'X-API-Key': PUBLIC})
            self.assertEqual(200, response.status_code)
            call = self.model.calls[-1]
            self.assertEqual(['search_adventure'], [tool['function']['name'] for tool in call.tools])
            for marker in ('notebook_ids', note_id, note['body']):
                self.assertNotIn(marker, json.dumps(call.messages) + response.text)

    async def test_parallel_sessions_share_commits_but_not_approval_authority(self):
        async with self.gateway():
            async def initialize(session):
                async with self.sessions.campaign_entry(OWNER, session, create=True) as entry:
                    return entry.runtime

            runtimes = await asyncio.gather(*(initialize(f's{i}') for i in range(8)))
            self.assertEqual(1, len({runtime.trusted.database for runtime in runtimes}))
            self.assertEqual(8, len({runtime.trusted.signing_key for runtime in runtimes}))
            self.assertEqual(8, len({id(runtime.memory) for runtime in runtimes}))
            await self.ask('s0', write=True)
            first, = await self.previews('s0')
            self.assertEqual([], await self.previews('s1'))
            await self.ask('s1', write=True)
            second, = await self.previews('s1')
            self.assertEqual(403, (await self.confirm('s1', first)).status_code)
            mixed = {**second, 'preview_token': first['preview_token']}
            self.assertEqual(403, (await self.confirm('s1', mixed)).status_code)
            replies = await asyncio.gather(self.confirm('s0', first), self.confirm('s1', second),
                                           self.confirm('s0', first))
            self.assertEqual([200, 200, 200], [reply.status_code for reply in replies])
            self.assertEqual(replies[0].json(), replies[2].json())
            committed = await self.sessions.blocking.run(receipts, runtimes[0].store)
            self.assertCountEqual([first['operation_id'], second['operation_id']],
                                  [row['operation_id'] for row in committed])
            self.assertCountEqual([row['note_id'] for row in committed], await runtimes[1].notebook_ids_async())

    async def test_catalog_is_bounded_and_older_notes_remain_readable(self):
        async with self.gateway():
            async with self.sessions.campaign_entry(OWNER, 'catalog', create=True) as entry:
                runtime = entry.runtime
                ids = [f'{i:032x}' for i in range(runtime.catalog_limit + 7)]

                def seed():
                    with runtime.store.connection() as db:
                        db.executemany('INSERT INTO hw3_notes VALUES(?,?,?,?,?)',
                                       [('A', note_id, 'alice', 'Camp', 'Day one') for note_id in ids])

                await self.sessions.blocking.run(seed)
            self.assertEqual(list(reversed(ids[-16:])), await self.ask('catalog'))
            self.assertEqual('Day one', (await self.read_note(OWNER, 'catalog', ids[0]))['body'])

    async def test_legacy_and_isolated_sessions_keep_temporary_databases(self):
        async with self.gateway():
            response = await self.client.post('/chat', json={'session_id': 'legacy', 'question': 'Where?'},
                                              headers={'X-API-Key': HUMAN})
            self.assertEqual(200, response.status_code)
            legacy, = self.sessions.entries.values()
            database = legacy.runtime.trusted.database
            self.assertTrue(database.is_file())
        self.assertFalse(database.exists())
        async with self.gateway(persist=False):
            paths = []
            for session in ('first', 'second'):
                async with self.sessions.campaign_entry(OWNER, session, create=True) as entry:
                    paths.append(entry.runtime.trusted.database)
            self.assertNotEqual(*paths)
        self.assertFalse(any(path.exists() for path in paths))
        self.assertFalse((self.root / 'notebooks').exists())

    def test_path_and_settings_are_server_owned(self):
        owner = Principal('../nested/name:кампанія', 'A')
        database = open_campaign_store(self.root, owner).database
        self.assertEqual(self.root / 'notebooks', database.parent)
        self.assertRegex(database.name, r'^[a-f0-9]{64}\.sqlite3$')
        keys = json.dumps({ALICE: {'principal': 'alice', 'campaigns': ['A']}})
        with patch('hw4.api.os.environ', {'HW4_API_KEYS_JSON': keys}) as environment:
            self.assertFalse(Settings.from_env().persist_notes)
            environment['HW4_PERSIST_NOTES'] = '1'
            self.assertTrue(Settings.from_env().persist_notes)
            self.assertFalse(Settings({ALICE: OWNER}).persist_notes)
            environment['HW4_PERSIST_NOTES'] = '0'
            self.assertFalse(Settings.from_env().persist_notes)
            environment['HW4_PERSIST_NOTES'] = 'invalid'
            with self.assertRaises(ValueError):
                Settings.from_env()
