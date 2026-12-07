from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from hw3.model import ModelError, CostBudgetExceeded
from hw3.openai_adapter import DollarBudget, OpenAIAdapter, MODEL, wire_messages


class PaidTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'budget.sqlite3'
        self.budget=DollarBudget(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_unknown_reservation_survives_restart_and_blocks_before_dispatch(self):
        small=DollarBudget(Path(self.temp.name)/'small.db',cap=20_000_000)
        small.reserve(1024)
        with self.assertRaises(CostBudgetExceeded):
            DollarBudget(small.path,cap=20_000_000).reserve(1024)
        called=[]
        adapter=OpenAIAdapter(small,key='test',transport=lambda *a:called.append(a))
        with self.assertRaises(CostBudgetExceeded): adapter.chat([],[],1024,4096,1)
        self.assertEqual(called,[])

    def test_settlement_frees_only_verified_difference(self):
        call,_=self.budget.reserve(1024)
        self.budget.settle(call,1500)
        self.assertEqual(self.budget.summary()['measured_usd'],.0000015)
        self.assertEqual(self.budget.summary()['unknown_reserved_usd'],0)
        with self.assertRaises(ModelError): self.budget.settle(call,0)
        with self.assertRaises(ValueError): DollarBudget(self.path,cap=999)
        with self.assertRaises(ValueError): DollarBudget(self.path,cap=1_000_000_001)

    def test_tool_ids_and_arguments_survive_roundtrip_without_mutation(self):
        messages=[{'role':'assistant','content':'','tool_calls':[{'id':'call_a','function':{'name':'search_adventure','arguments':{'query':'Nell','filters':{}}}}]},
                  {'role':'tool','tool_name':'search_adventure','content':'validated evidence'}]
        original=deepcopy(messages); result=wire_messages(messages)
        self.assertEqual(messages,original)
        self.assertEqual(result[1]['tool_call_id'],'call_a')
        self.assertEqual(json.loads(result[0]['tool_calls'][0]['function']['arguments']),{'query':'Nell','filters':{}})

    def test_unexecuted_call_is_explicitly_not_evidence(self):
        result=wire_messages([{'role':'assistant','tool_calls':[{'id':'call_a','function':{'name':'save_session_note','arguments':{}}}]},
                              {'role':'user','content':'finish'}])
        self.assertEqual(result[1]['role'],'tool')
        self.assertIn('did not execute',result[1]['content'])
        with self.assertRaises(ModelError): wire_messages([{'role':'tool','tool_name':'x','content':'fake'}])

    def test_native_response_and_measured_cached_billing(self):
        requests=[]
        def transport(body,timeout):
            requests.append(body)
            return {'model':MODEL,'id':'safe-id','usage':{'prompt_tokens':100,'completion_tokens':10,
                    'prompt_tokens_details':{'cached_tokens':20}},'choices':[{'finish_reason':'tool_calls',
                    'message':{'content':None,'tool_calls':[{'id':'call_a','function':{'name':'search_adventure','arguments':'{"query":"Nell","filters":{}}'}}]}}]}
        adapter=OpenAIAdapter(self.budget,key='never-log-key',transport=transport)
        response=adapter.chat([{'role':'user','content':'lookup'}],[{'type':'function','function':{'name':'search_adventure'}}],64,8192,5)
        self.assertEqual(response['message']['tool_calls'][0]['function']['arguments']['query'],'Nell')
        self.assertFalse(requests[0]['parallel_tool_calls'])
        self.assertNotIn('response_format',requests[0])
        self.assertAlmostEqual(adapter.calls[0]['api_charge_usd'],.0000195)
        self.assertNotIn('never-log-key',json.dumps(adapter.calls))
        self.assertNotIn('messages',json.dumps(adapter.calls))

    def test_failure_keeps_upper_reservation(self):
        def transport(*args): raise ModelError('openai_http_503')
        adapter=OpenAIAdapter(self.budget,key='test',transport=transport)
        with self.assertRaises(ModelError): adapter.chat([],[],64,4096,5)
        self.assertIsNone(adapter.calls[0]['api_charge_usd'])
        self.assertGreater(self.budget.summary()['unknown_reserved_usd'],0)

    def test_final_schema_is_explicit_and_locally_bounded(self):
        sent=[]
        def transport(body,timeout):
            sent.append(body)
            return {'model':MODEL,'usage':{'prompt_tokens':1,'completion_tokens':1},'choices':[{'finish_reason':'stop','message':{'content':'{}'}}]}
        adapter=OpenAIAdapter(self.budget,key='test',transport=transport)
        adapter.response_schema={'type':'object','additionalProperties':False,'required':['answer'],
                                 'properties':{'answer':{'type':'string','maxLength':10}}}
        adapter.chat([],[],64,4096,5)
        self.assertTrue(sent[0]['response_format']['json_schema']['strict'])
        self.assertNotIn('maxLength',sent[0]['response_format']['json_schema']['schema']['properties']['answer'])
        self.assertEqual(adapter.response_schema['properties']['answer']['maxLength'],10)

    def test_invalid_usage_cannot_release_reservation(self):
        adapter=OpenAIAdapter(self.budget,key='test',transport=lambda *a:{'usage':{'prompt_tokens':999999,'completion_tokens':1}})
        with self.assertRaises(ModelError): adapter.chat([],[],64,4096,5)
        self.assertGreater(self.budget.summary()['unknown_reserved_usd'],0)

    def test_concurrent_reservations_never_exceed_cap(self):
        from concurrent.futures import ThreadPoolExecutor
        def reserve(_):
            try:
                self.budget.reserve(64)
                return True
            except CostBudgetExceeded:
                return False
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes=list(pool.map(reserve,range(60)))
        self.assertTrue(any(outcomes))
        self.assertFalse(all(outcomes))
        self.assertLessEqual(self.budget.summary()['unknown_reserved_usd'],1)
        self.assertGreaterEqual(self.budget.summary()['remaining_safe_usd'],0)
