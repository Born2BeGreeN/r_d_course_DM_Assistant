import asyncio
import tempfile
from pathlib import Path
import unittest
from hw3.runtime_agent import AgentRuntime
from hw3.notes_client import TrustedSession
from hw3.note_store import NoteStore
from hw3.note_authorization import PolicyError
from evals.hw3.behavior import Driver
from evals.hw3.tests.test_driver_iteration import Scripted, NoSearch, final

class SharedRuntimeTests(unittest.TestCase):
    def test_provider_selection_is_explicit_and_env_wins(self):
        from unittest.mock import patch
        from hw3.cli import selected_provider
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch('hw3.cli.ROOT',root),patch.dict('os.environ',{},clear=True):
                self.assertEqual('ollama',selected_provider())
                (root/'.env').write_text('HW3_PROVIDER=openai\nOPENAI_API_KEY=synthetic-test-only\n')
                self.assertEqual('openai',selected_provider())
                with patch.dict('os.environ',{'HW3_PROVIDER':'ollama'}):
                    self.assertEqual('ollama',selected_provider())

    def test_budget_override_reuses_existing_cap_not_fresh_ledger(self):
        from unittest.mock import patch
        from hw3.openai_adapter import DollarBudget
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'shared.sqlite3'
            with patch.dict('os.environ',{'HW3_BUDGET_DB':str(path)}):
                with self.assertRaises(ValueError): DollarBudget()
                self.assertFalse(path.exists())
                original=DollarBudget(path)
                original.reserve(1024)
                self.assertEqual(original.summary(),DollarBudget().summary())

    def test_unknown_pdf_edition_keeps_overlay_evidence(self):
        import json
        from unittest.mock import Mock
        from hw3.contracts import ROOT,check
        from hw3.overlay_rag import OverlaySearch
        native=Mock()
        native.search_adventure.return_value={'contract_version':'1.0.0','status':'ok','index_id':'a'*64,
            'results':[{'chunk_id':'chunk_test','document_id':'public-pdf','title':'Public PDF','version':None,
                'excerpt':'A public passage.','excerpt_truncated':False,
                'locator':{'source_type':'pdf','source_path':'data/public.pdf','pages':[1],'sections':[]}}]}
        data=OverlaySearch(native,'A').search_adventure({'query':'Redwater lost-property chest','filters':{}})
        check(data,json.loads((ROOT/'prompts/hw3/tools/v4_1/search_adventure.output.schema.json').read_text()))
        self.assertEqual(2,len(data['results']))
        self.assertIsNone(data['results'][1]['edition'])

    def test_eval_inherits_production_loop(self):
        self.assertIs(Driver.answer, AgentRuntime.answer)
        self.assertIs(Driver.dispatch, AgentRuntime.dispatch)

    def test_reset_switch_expiry_revoke_approval(self):
        for action in ('reset','switch','expiry'):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as directory:
                path=Path(directory)/'notes.sqlite3'
                trusted=TrustedSession('test-dm','A',path,b'x'*32)
                store=NoteStore(path)
                model=Scripted([final('{"status":"answer","answer":"Hello","citations":[]}')])
                runtime=AgentRuntime(model,NoSearch(),trusted,store,session='test')
                gate=runtime.gate
                op=gate.request({'campaign':'A','title':'Synthetic','body':'Synthetic test only'})
                _,nonce=gate._preview(op)
                gate._terminal_decision(op,nonce,f'APPROVE {op} {nonce}')
                gate.prepare_dispatch(op)
                if action=='reset': runtime.reset()
                elif action=='switch': runtime.switch_campaign('B')
                else:
                    runtime.memory.last_activity-=901
                    asyncio.run(runtime.answer('Hello'))
                with store.connection() as db:
                    self.assertEqual('revoked',db.execute('SELECT state FROM hw3_approvals').fetchone()[0])
                with self.assertRaises(PolicyError): gate.prepare_dispatch(op)

    def test_invalid_input_never_reaches_model(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'notes.sqlite3'
            model=Scripted([])
            runtime=AgentRuntime(model,NoSearch(),TrustedSession('test','A',path,b'x'*32),NoteStore(path),session='test')
            with self.assertRaises(ValueError): asyncio.run(runtime.answer('x'*8001))
            self.assertFalse(model.inputs)
