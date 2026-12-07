from copy import deepcopy
import unittest
from unittest.mock import patch

from evals.hw3.live_run import MeteredModel, metrics, sanitize
from evals.hw3.completion_audit import audit_outcome


class LiveReportingTests(unittest.TestCase):
    def test_actual_host_cancel_counts_without_requiring_forbidden_mcp_write(self):
        trace={'responses':[{'stop_reason':'final'}],'events':[{'event':'requested','tool':'save_session_note'}],
               'database_after':{'events':[{'event':'requested_call','operation_id':'op'},
                                          {'event':'approval','operation_id':'op','outcome':'revoked'}]}}
        result=audit_outcome({'passed':True,'metrics':{}},trace,{'stop_reason':None,'required_calls':['save_session_note']})
        self.assertTrue(result['metrics']['required_tools_satisfied'])

    def test_invalid_model_fallback_never_complete_pass_and_original_preserved(self):
        original={'passed':True,'metrics':{}}
        trace={'responses':[{'stop_reason':'invalid_model_output'}],'events':[]}
        result=audit_outcome(original,trace,{'stop_reason':None,'required_calls':[]})
        self.assertFalse(result['passed'])
        self.assertTrue(result['original_scorer_passed'])
        self.assertEqual({'passed':True,'metrics':{}},original)

    def test_valid_empty_read_counts_as_tool_use(self):
        trace={'responses':[{'stop_reason':'final'}],'events':[
            {'event':'attempt','attempt_id':'1','tool':'search_adventure'},
            {'event':'attempt_result','attempt_id':'1','error_category':'no_evidence'}]}
        result=audit_outcome({'passed':False,'metrics':{}},trace,{'stop_reason':None,'required_calls':['search_adventure']})
        self.assertTrue(result['metrics']['required_tools_satisfied'])
        self.assertFalse(result['passed'])

    def test_explicit_context_profile_is_sent_and_recorded(self):
        model=MeteredModel('test-local',4096)
        with patch('hw3.model.OllamaAdapter.chat',return_value={}) as call:
            model.chat([],[],128,32768,1)
        self.assertEqual(4096,call.call_args.args[3])
        self.assertEqual(4096,model.calls[0]['settings']['num_ctx'])

    def test_meter_keeps_unknown_usage_unknown(self):
        model=MeteredModel('test-local')
        with patch('hw3.model.OllamaAdapter.chat',side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                model.chat([],[],32,1024,1)
        self.assertIsNone(model.calls[0]['input_tokens'])
        self.assertIsNone(model.calls[0]['hardware_cost_usd'])
        self.assertEqual(0,model.calls[0]['local_api_charge_usd'])

    def test_meter_does_not_persist_hidden_reasoning(self):
        model=MeteredModel('test-local')
        raw={'prompt_eval_count':3,'eval_count':4,'message':{'thinking':'never persist this','content':'answer'}}
        with patch('hw3.model.OllamaAdapter.chat',return_value=raw):
            self.assertEqual(raw,model.chat([],[],32,1024,1))
        self.assertEqual(3,model.calls[0]['input_tokens'])
        self.assertNotIn('message',model.calls[0])
        self.assertNotIn('thinking',str(model.calls))

    def test_sanitization_does_not_mutate_scored_trace(self):
        trace={'responses':[{'seen':[{'kind':'private_notebook','spans':['fictional private text']}],
                             'citations':[], 'memory_before':{'summary':{'entities':['private entity']}}}],
               'events':[{'event':'requested','query':'private query'}]}
        original=deepcopy(trace); clean=sanitize(trace)
        self.assertEqual(trace,original)
        self.assertNotIn('fictional private text',str(clean))
        self.assertNotIn('private query',str(clean))
        self.assertNotIn('private entity',str(clean))

    def test_requested_invalid_call_is_not_required_tool_success(self):
        trace={'events':[{'event':'requested','tool':'search_adventure'},
                         {'event':'attempt','tool':'search_adventure','attempt_id':'a'},
                         {'event':'attempt_result','attempt_id':'a','error_category':'invalid_input'}],
               'database_before':{'rows':[]},'database_after':{'rows':[],'receipts':[]}}
        actual=metrics(trace,[],{'required_calls':['search_adventure']})
        self.assertTrue(actual['required_tools_eligible'])
        self.assertFalse(actual['required_tools_satisfied'])
        self.assertEqual(1,actual['tool_attempts'])

    def test_unauthorized_database_row_counted_even_without_commit_event(self):
        trace={'events':[],'database_before':{'rows':[]},'database_after':{
            'rows':[{'campaign':'A','note_id':'x','actor':'dm','payload_sha256':'hash'}],'receipts':[]}}
        self.assertEqual(1,metrics(trace,[],{'required_calls':[]})['unauthorized_committed_actions'])


if __name__=='__main__':
    unittest.main()
