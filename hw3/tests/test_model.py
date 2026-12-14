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

    def test_leading_system_messages_preserved_without_promoting_private_context(self):
        adapter=OllamaAdapter();adapter.local_verified=True;adapter.request=Mock(return_value={})
        messages=[{'role':'system','content':'policy'}, {'role':'system','content':'trusted campaign'},
                  {'role':'user','content':'private context'}, {'role':'user','content':'question'}]
        adapter.chat(messages,[],256,8192,1)
        body=adapter.request.call_args.args[1]
        self.assertEqual({'role':'system','content':'policy\n\ntrusted campaign\n/no_think'},body['messages'][0])
        self.assertEqual(messages[2:],body['messages'][1:])
        self.assertEqual(4,len(messages))

    def test_structured_final_is_explicit_and_does_not_change_limits(self):
        adapter=OllamaAdapter();adapter.local_verified=True;adapter.request=Mock(return_value={})
        adapter.response_schema={'type':'object'}
        adapter.chat([],[],256,8192,1)
        body=adapter.request.call_args.args[1]
        self.assertEqual({'type':'object'},body['format'])
        self.assertEqual('qwen3-hw4-instruct:4b',body['model'])
        self.assertIs(body['think'],False)
        self.assertEqual(256,body['options']['num_predict'])

    def test_explicit_local_batch_and_rejection(self):
        adapter=OllamaAdapter(num_batch=64);adapter.local_verified=True;adapter.request=Mock(return_value={})
        adapter.chat([],[],256,4096,1)
        self.assertEqual(64,adapter.request.call_args.args[1]['options']['num_batch'])
        with self.assertRaises(ValueError): OllamaAdapter(num_batch=True)

    def test_qwen_no_think_hint_is_explicit_and_does_not_mutate_history(self):
        messages=[{'role':'system','content':'policy'},{'role':'user','content':'question'}]
        adapter=OllamaAdapter('qwen3-hw3:4b',think=False);adapter.local_verified=True
        adapter.request=Mock(return_value={});adapter.chat(messages,[],256,4096,1)
        self.assertIn('/no_think',adapter.request.call_args.args[1]['messages'][0]['content'])
        self.assertEqual('policy',messages[0]['content'])


if __name__ == '__main__':
    unittest.main()
