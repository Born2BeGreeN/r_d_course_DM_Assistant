import json
import unittest
from unittest.mock import Mock

from hw3.contracts import ROOT
from hw3.retrieval_probe import run


class RetrievalProbeTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / 'prompts/hw3/retrieval_probe_v1.json').read_text(encoding='utf-8'))
        self.schema = json.loads((ROOT / 'prompts/hw3/tools/v1/search_adventure.input.schema.json').read_text())

    def test_real_contract_and_model_selected_dispatch(self):
        result = {'contract_version': '1.0.0', 'status': 'ok', 'index_id': 'a'*64, 'results': [
            {'chunk_id': 'chunk_fixture', 'document_id': 'fixture', 'title': 'Fixture', 'version': '1',
             'excerpt': 'Synthetic fixture: square means freight.', 'excerpt_truncated': False,
             'locator': {'source_type': 'html', 'source_path': 'fixture.html', 'pages': [],
                         'sections': [{'section': 'Ledger', 'anchor': 'ledger'}]}}]}
        search = Mock(return_value=result)
        def scripted(messages, tools, *args):
            self.assertEqual(tools[0]['function']['parameters'], self.schema)
            if messages[-1]['role'] == 'user':
                search.assert_not_called()
                return {'message': {'role': 'assistant', 'tool_calls': [{'function': {
                    'name': 'search_adventure', 'arguments': self.config['expected_arguments']}}]}}
            self.assertEqual(json.loads(messages[-1]['content']), result)
            return {'message': {'role': 'assistant', 'content': 'Квадрат означає вантаж. chunk_fixture'}}
        adapter = Mock(); adapter.chat.side_effect = scripted
        report = run(adapter, search, self.config)
        self.assertEqual(report['status'], 'passed')
        self.assertEqual(search.call_count, 1)
        self.assertEqual(adapter.chat.call_count, 2)

    def test_scope_drift_rejected(self):
        adapter = Mock(); search = Mock()
        adapter.chat.return_value = {'message': {'role': 'assistant', 'tool_calls': [{'function': {
            'name': 'search_adventure', 'arguments': {'query': 'square ledger mark', 'filters': {}}}}]}}
        report = run(adapter, search, self.config)
        self.assertEqual(report['stop_reason'], 'invalid_native_call_or_scope')
        search.assert_not_called()

    def test_prose_call_never_dispatches(self):
        adapter = Mock(); search = Mock()
        adapter.chat.return_value = {'message': {'role': 'assistant', 'content': 'search_adventure(...)'}}
        report = run(adapter, search, self.config)
        self.assertEqual(report['status'], 'failed')
        search.assert_not_called()


if __name__ == '__main__':
    unittest.main()
