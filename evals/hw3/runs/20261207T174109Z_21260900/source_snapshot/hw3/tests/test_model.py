import unittest
from unittest.mock import Mock

from hw3.model import OllamaAdapter, ModelError


class ModelTests(unittest.TestCase):
    def test_thinking_control_and_unchanged_limits(self):
        for setting in (None, False, True):
            adapter = OllamaAdapter('qwen3:4b', think=setting)
            adapter.local_verified = True
            adapter.request = Mock(return_value={})
            adapter.chat([], [], 768, 32768, 12)
            path, body, timeout = adapter.request.call_args.args
            self.assertEqual(path, '/api/chat')
            self.assertEqual(timeout, 12)
            self.assertEqual(body['options']['num_predict'], 768)
            self.assertEqual(body['options']['num_ctx'], 32768)
            if setting is None:
                self.assertNotIn('think', body)
            else:
                self.assertIs(body['think'], setting)

    def test_no_uninspected_generation(self):
        adapter = OllamaAdapter('qwen3:4b', think=False)
        adapter.request = Mock()
        with self.assertRaises(ModelError):
            adapter.chat([], [], 768, 32768, 12)
        adapter.request.assert_not_called()


if __name__ == '__main__':
    unittest.main()
