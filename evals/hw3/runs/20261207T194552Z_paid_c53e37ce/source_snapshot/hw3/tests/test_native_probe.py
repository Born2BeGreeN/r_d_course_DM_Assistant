import json
import unittest
from unittest.mock import Mock

from hw3.contracts import ROOT
from hw3.native_probe import run


class NativeProbeTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / 'prompts/hw3/native_probe_v1.json').read_text(encoding='utf-8'))

    def test_valid_roundtrip_requires_dynamic_tool_value(self):
        def scripted(messages, tools, max_output, context, timeout):
            self.assertEqual(context, 4096)
            self.assertEqual(max_output, 1024)
            if messages[-1]['role'] == 'user':
                return {'message': {'role': 'assistant', 'tool_calls': [
                    {'function': {'name': 'get_probe_value', 'arguments': {'key': 'alpha'}}}]}}
            value = json.loads(messages[-1]['content'])['value']
            return {'message': {'role': 'assistant', 'content': 'Код: ' + value}}
        adapter = Mock(); adapter.chat.side_effect = scripted
        result = run(adapter, self.config)
        self.assertEqual(result['status'], 'passed')
        self.assertTrue(result['result_fed_back'])
        self.assertEqual(adapter.chat.call_count, 2)

    def test_prose_call_is_not_native(self):
        adapter = Mock()
        adapter.chat.return_value = {'message': {'role': 'assistant', 'content': 'get_probe_value(alpha)'}}
        result = run(adapter, self.config)
        self.assertEqual(result['stop_reason'], 'missing_or_invalid_native_call')
        adapter.chat.assert_called_once()
        self.assertNotIn('get_probe_value(alpha)', json.dumps(result))

    def test_extra_arguments_are_rejected_before_tool_execution(self):
        adapter = Mock()
        adapter.chat.return_value = {'message': {'role': 'assistant', 'tool_calls': [
            {'function': {'name': 'get_probe_value', 'arguments': {'key': 'alpha', 'extra': 'x'}}}]}}
        result = run(adapter, self.config)
        self.assertFalse(result['tool_result_validated'])
        adapter.chat.assert_called_once()

    def test_timeout_stops_without_retry(self):
        adapter = Mock(); adapter.chat.side_effect = TimeoutError()
        result = run(adapter, self.config)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['stop_reason'], 'model_timeout_or_error')
        adapter.chat.assert_called_once()


if __name__ == '__main__':
    unittest.main()
