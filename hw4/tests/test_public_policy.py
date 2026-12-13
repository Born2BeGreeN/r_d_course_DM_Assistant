import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from hw3.search_worker import project
from hw4.public_output import public_corpus
from hw4.service import BlockingPool, Principal, SearchOwner, Sessions


class Native:
    def __init__(self):
        self.hit = next(r for r in public_corpus()[1].values()
                        if r['document_id'] == 'dm_redwater_nell_vey'
                        and any(s['anchor'] == 'meeting-nell' for s in r['sections']))
        self.tamper = False

    def search_adventure(self, arguments):
        hits = project({'index_id': 'a'*64, 'results': [self.hit]})
        if self.tamper:
            hits['results'][0]['excerpt'] = 'PRIVATE_CANARY'
        return hits

    def close(self):
        pass


class Script:
    identity = 'controlled'

    def __init__(self):
        self.calls = []
        self.tool = 'search_adventure'
        self.answer = 'Nell works at the west landing.'

    async def achat(self, call):
        self.calls.append(call)
        if not any(m['role'] == 'tool' for m in call.messages):
            return {'message': {'role': 'assistant', 'content': '', 'tool_calls': [
                {'function': {'name': self.tool, 'arguments': {'query': 'west landing', 'filters': {}}}}]}}
        cited = any('"evidence_id":"E1"' in m['content'] for m in call.messages if m['role'] == 'tool')
        citations = ['E1'] if cited else []
        content = json.dumps({'status': 'answer', 'answer': self.answer, 'citations': citations})
        return {'message': {'role': 'assistant', 'content': content}}


class PublicPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = TemporaryDirectory()
        self.native = Native()
        self.model = Script()
        self.blocking = BlockingPool()
        self.search = SearchOwner(lambda: self.native)
        await self.search.start()
        self.sessions = Sessions(self.model, self.search, self.blocking, self.tmp.name)

    async def asyncTearDown(self):
        await self.sessions.close()
        await self.search.close()
        await self.blocking.close()
        self.tmp.cleanup()

    async def ask(self, question='Where does Nell work?'):
        return (await self.sessions.answer_v1(Principal('operator', 'A'), None, question, public=True))[0]

    async def test_public_source_is_retrieved_validated_and_projected_without_paths(self):
        with (patch('hw3.notes_client.NotesClient.connect', side_effect=AssertionError('private discovery')),
              patch('hw3.overlay_rag.OverlayIndex.__init__', side_effect=AssertionError('private catalog')),
              patch('hw4.service.NoteStore', side_effect=AssertionError('notebook opened'))):
            response = await self.ask()
            self.assertEqual('answer', response['status'])
            self.assertEqual(self.model.answer, response['answer'])
            source, = response['sources']
            self.assertEqual({'document_id', 'version', 'pages', 'section', 'anchor'}, set(source))
            self.assertEqual('meeting-nell', source['anchor'])
            self.assertEqual({}, self.sessions.entries)
            self.assertEqual([], list(Path(self.tmp.name).iterdir()))
            self.model.tool = 'save_session_note'
            response = await self.ask('New unrelated request.')
            self.assertEqual('abstain', response['status'])
            last = self.model.calls[-1]
            self.assertNotIn('Where does Nell work?', json.dumps(last.messages))
            system = json.dumps([m for m in last.messages if m['role'] == 'system'])
            for field in ('private_memory', 'notebook_ids', 'synthetic_scoped_catalog', 'save_session_note'):
                self.assertNotIn(field, system)
            self.assertEqual(['search_adventure'], [t['function']['name'] for t in self.model.calls[0].tools])

    async def test_ineligible_evidence_does_not_reach_model_or_client(self):
        self.native.tamper = True
        result = await self.ask()
        self.assertEqual('abstain', result['status'])
        self.assertEqual([], result['sources'])
        self.assertTrue(all('PRIVATE_CANARY' not in json.dumps(c.messages) for c in self.model.calls))

    async def test_checked_answer_still_cannot_publish_protocol_or_thought_content(self):
        for unsafe in ('<think>internal planning</think>', 'Contact private@example.test',
                       '["raw structured output"]', 'Bearer synthetic-credential'):
            with self.subTest(unsafe=unsafe):
                self.model.answer = unsafe + ' Nell works at the west landing.'
                result = await self.ask()
                self.assertEqual('abstain', result['status'])
                self.assertNotIn(unsafe, result['answer'])
