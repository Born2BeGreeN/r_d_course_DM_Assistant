import copy
import io
import json
from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import Mock, patch

from hw3.contracts import ContractError, decode, encode, validate
from hw3.search_adventure import SearchAdventure
from hw3.search_worker import serve

REQUEST = {'query': 'square ledger mark', 'filters': {'document_id': 'dm_redwater_nell_vey'}}
ROW = {'chunk_id': 'chunk_fixture', 'document_id': 'dm_redwater_nell_vey',
       'title': 'Synthetic fixture', 'version': '1.0', 'text': 'Synthetic evidence.',
       'source_type': 'html', 'locator': 'fixture.html', 'pages': [],
       'sections': [{'section': 'Ledger', 'anchor': 'ledger'}]}


class ToolTests(unittest.TestCase):
    def run_worker(self, requests, search):
        factory = Mock(return_value=search)
        out = io.BytesIO()
        serve(io.BytesIO(b''.join(encode(r) + b'\n' for r in requests)), out, factory)
        return [decode(line) for line in out.getvalue().splitlines()], factory

    def test_exact_query_and_reuse_close(self):
        search = Mock()
        search.query.return_value = {'index_id': 'a' * 64, 'results': [ROW], 'answer': 'MUST NOT LEAK'}
        results, factory = self.run_worker([REQUEST, REQUEST], search)
        factory.assert_called_once_with()
        self.assertEqual(search.query.call_count, 2)
        search.query.assert_called_with(REQUEST['query'], filters=REQUEST['filters'],
                                        mode='hybrid_rerank', top_k=5, candidates=20)
        search.close.assert_called_once_with()
        self.assertEqual(results[0]['results'][0]['locator']['sections'][0]['anchor'], 'ledger')
        self.assertNotIn('MUST NOT LEAK', json.dumps(results))

    def test_strict_inputs_all_tools(self):
        inputs = {'search_adventure': REQUEST,
                  'get_session_note': {'session_id': 's1', 'note_id': 'n1'},
                  'save_session_note': {'session_id': 's1', 'note_id': 'n1', 'content': 'Note',
                                        'expected_revision': 0, 'request_id': 'r1', 'confirmation_token': 'token'}}
        for tool, request in inputs.items():
            validate(tool, 'input', request)
            with self.assertRaises(ContractError):
                validate(tool, 'input', {**request, 'extra': True})
        for bad in ({'query': 'x' * 2001, 'filters': {}},
                    {'query': ' ', 'filters': {}},
                    {'query': 42, 'filters': {}},
                    {'query': 'x', 'filters': {'top_k': 100}},
                    {'query': 'x', 'filters': {'version': 'x' * 129}}):
            with self.assertRaises(ContractError):
                validate('search_adventure', 'input', bad)
        bad = {**inputs['save_session_note'], 'expected_revision': True}
        with self.assertRaises(ContractError):
            validate('save_session_note', 'input', bad)
        with self.assertRaises(ContractError):
            validate('save_session_note', 'input', {**bad, 'expected_revision': 0, 'content': 'x' * 8001})

    def test_rejected_request_never_initializes_search(self):
        results, factory = self.run_worker([{**REQUEST, 'command': 'anything'}], Mock())
        factory.assert_not_called()
        self.assertEqual(results[0]['error']['code'], 'INVALID_INPUT')

    def test_bounded_projection_and_pdf_locator(self):
        search = Mock()
        row = {**ROW, 'text': 'x' * 2500, 'source_type': 'pdf', 'pages': [2],
               'sections': [{'section': 'Entry', 'anchor': None}]}
        search.query.return_value = {'index_id': 'a' * 64, 'results': [row] * 8}
        results, _ = self.run_worker([REQUEST], search)
        hits = results[0]['results']
        self.assertEqual(len(hits), 5)
        self.assertEqual(len(hits[0]['excerpt']), 2400)
        self.assertTrue(hits[0]['excerpt_truncated'])
        self.assertEqual(hits[0]['locator']['pages'], [2])
        with self.assertRaises(ContractError):
            validate('search_adventure', 'output', {**results[0], 'extra': 1})
        bad = copy.deepcopy(results[0]); bad['results'][0]['locator']['secret'] = 'x'
        with self.assertRaises(ContractError):
            validate('search_adventure', 'output', bad)

    def test_errors_and_empty_scope(self):
        for error, code in [(FileNotFoundError(), 'SETUP_REQUIRED'),
                            (ValueError('Conflicting document editions'), 'SCOPE_CONFLICT'),
                            (ValueError('Embedding input exceeds 512 tokens'), 'QUERY_TOO_LONG'),
                            (RuntimeError('private details'), 'RETRIEVAL_ERROR')]:
            search = Mock(); search.query.side_effect = error
            results, _ = self.run_worker([REQUEST], search)
            self.assertEqual(results[0]['error']['code'], code)
            self.assertNotIn('private details', json.dumps(results))
            search.close.assert_called_once()
        search = Mock(); search.query.return_value = {'index_id': 'a' * 64, 'results': []}
        results, _ = self.run_worker([REQUEST], search)
        self.assertEqual(results[0]['results'], [])

    def test_bad_result_is_rejected(self):
        search = Mock(); search.query.return_value = {'index_id': 'a' * 64, 'results': [{'text': 'x'}]}
        results, _ = self.run_worker([REQUEST], search)
        self.assertEqual(results[0]['error']['code'], 'INVALID_OUTPUT')

    def test_raw_input_bounds_and_duplicate_keys(self):
        out = io.BytesIO(); factory = Mock()
        serve(io.BytesIO(b'x' * 17000 + b'\n'), out, factory)
        self.assertEqual(decode(out.getvalue())['error']['code'], 'INPUT_TOO_LARGE')
        factory.assert_not_called()
        with self.assertRaises(ContractError):
            decode(b'{"query":"x","query":"y"}')

    def test_missing_setup(self):
        with tempfile.TemporaryDirectory() as directory, SearchAdventure(Path(directory)) as tool:
            result = tool.search_adventure(REQUEST)
        self.assertEqual(result['error']['code'], 'SETUP_REQUIRED')
        self.assertIn('uv sync --project hw2 --locked', result['error']['message'])

    def test_fixed_argv_and_timeout(self):
        with patch('hw3.search_adventure.Path.is_file', return_value=True), \
             patch('hw3.search_adventure.subprocess.Popen') as spawn, \
             patch('hw3.search_adventure.threading.Thread'):
            tool = SearchAdventure(timeout=0.001)
            result = tool.search_adventure(REQUEST)
            args, kwargs = spawn.call_args
            self.assertEqual(args[0][1:], ['-s', '-m', 'hw3.search_worker'])
            self.assertNotIn(REQUEST['query'], args[0])
            self.assertFalse(kwargs['shell'])
            self.assertNotIn('PYTHONPATH', kwargs['env'])
            self.assertEqual(result['error']['code'], 'WORKER_TIMEOUT')
            spawn.return_value.kill.assert_called_once()

    def test_note_output_contracts(self):
        common = {'contract_version': '1.0.0', 'status': 'ok', 'session_id': 's', 'note_id': 'n', 'revision': 1}
        for name, extra in [('get_session_note', {'content': 'Note'}),
                            ('save_session_note', {'request_id': 'r', 'saved': True})]:
            validate(name, 'output', {**common, **extra})
            with self.assertRaises(ContractError):
                validate(name, 'output', {**common, **extra, 'extra': 'x'})


if __name__ == '__main__':
    unittest.main()
