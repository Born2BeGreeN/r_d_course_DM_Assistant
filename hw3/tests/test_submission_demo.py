import asyncio
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hw3.contracts import ROOT
from hw3.demo import selected_model, read_demo_note


class SubmissionDemoTests(unittest.TestCase):
    def test_environment_precedence_and_allowlisted_dotenv(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'.env').write_text('IGNORED_PROVIDER_KEY=example-only\nHW3_MODEL="fixture-model:file"\n',encoding='utf-8')
            with patch.dict(os.environ,{},clear=True):
                self.assertEqual('fixture-model:file',selected_model(root))
            with patch.dict(os.environ,{'HW3_MODEL':'fixture-model:process'},clear=True):
                self.assertEqual('fixture-model:process',selected_model(root))

    def test_default_requires_no_key_or_env_file(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{},clear=True):
            self.assertEqual('qwen3-hw4-instruct:4b',selected_model(Path(folder)))

    def test_actual_sdk_stdio_read_not_handler_call(self):
        config=json.loads((ROOT/'prompts/hw3/demo_note_v1.json').read_text(encoding='utf-8'))
        result=asyncio.run(read_demo_note(config))
        self.assertEqual('actual_sdk_stdio_subprocess',result['transport'])
        self.assertEqual(['get_session_note','save_session_note'],result['advertised_tools'])
        self.assertEqual(hashlib.sha256(config['body'].encode()).hexdigest(),result['body_sha256'])
        self.assertEqual(0,result['agent_committed_writes'])
        self.assertNotIn('body',result)
        self.assertTrue(any(e['event']=='attempt' for e in result['events']))
