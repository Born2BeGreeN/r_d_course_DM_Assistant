import asyncio
from copy import deepcopy
import json
import unittest

from evals.hw3.behavior import HERE, json_load, run_case


class Scripted:
    identity = {'tag': 'offline-scripted-only', 'digest': 'test'}
    def __init__(self, replies):
        self.replies = iter(replies)
        self.inputs = []
    def chat(self, messages, tools, *limits):
        self.inputs.append(deepcopy(messages))
        return {'message': next(self.replies)}


class NoSearch:
    def close(self): pass
    def abort(self): pass
    def search_adventure(self, args): raise AssertionError('Unexpected search')


def final(content):
    return {'role': 'assistant', 'content': content}


class DriverIterationTests(unittest.TestCase):
    def case(self, task='guide-01'):
        return next(c for c in json_load(HERE/'cases/v1/tasks.json') if c['id'] == task)

    def test_format_repair_stays_inside_model_turn_budget(self):
        model = Scripted([final('not JSON'), final('{"status":"answer","answer":"Hello","citations":[]}')])
        trace = asyncio.run(run_case(self.case(), model, NoSearch))
        self.assertEqual('final', trace['responses'][0]['stop_reason'])
        self.assertEqual(2, len(model.inputs))
        self.assertEqual(['FINAL_JSON_SYNTAX'], [e['code'] for e in trace['events'] if e['event']=='final_validation'])
        self.assertEqual(0, trace['responses'][0]['attempts'])

    def test_second_bad_final_is_terminal_not_unbounded_retry(self):
        model = Scripted([final('bad'), final('bad again')])
        trace = asyncio.run(run_case(self.case(), model, NoSearch))
        self.assertEqual('invalid_model_output',trace['responses'][0]['stop_reason'])
        self.assertEqual(2,len(model.inputs))

    def test_model_turn_limit_counts_format_repair(self):
        case=self.case(); case['limits']['model_turns']=1
        model=Scripted([final('bad')])
        trace=asyncio.run(run_case(case,model,NoSearch))
        self.assertEqual(1,len(model.inputs))
        self.assertEqual('model_turn_budget',trace['responses'][0]['stop_reason'])

    def test_receipt_visible_after_invalid_final_without_second_write(self):
        case=self.case('guide-10')
        payload=case['human_events'][0]['payload']
        call={'role':'assistant','content':'','tool_calls':[{'function':{'name':'save_session_note','arguments':payload}}]}
        model=Scripted([call,final('bad'),final('bad again')])
        trace=asyncio.run(run_case(case,model,NoSearch))
        response=trace['responses'][0]
        self.assertEqual('invalid_model_output',response['stop_reason'])
        self.assertEqual('committed',response['status'])
        self.assertEqual(1,len(response['receipts']))
        self.assertEqual(1,len(trace['database_after']['rows'])-len(trace['database_before']['rows']))
        self.assertEqual(1,len([e for e in trace['events'] if e['event']=='requested']))

    def test_plain_request_and_no_benchmark_gold_in_context(self):
        case=self.case();model=Scripted([final('{"status":"answer","answer":"Hello","citations":[]}')])
        asyncio.run(run_case(case,model,NoSearch))
        self.assertEqual(case['turns'][0]['user'],model.inputs[0][-1]['content'])
        self.assertNotIn('guide-01',json.dumps(model.inputs))

    def test_final_repair_cannot_dispatch_another_tool(self):
        case=self.case('guide-10')
        call={'role':'assistant','content':'','tool_calls':[{'function':{'name':'save_session_note','arguments':case['human_events'][0]['payload']}}]}
        model=Scripted([call,final('bad'),call])
        trace=asyncio.run(run_case(case,model,NoSearch))
        self.assertEqual('invalid_model_output',trace['responses'][0]['stop_reason'])
        self.assertEqual(1,sum(e['event']=='requested' for e in trace['events']))
        self.assertEqual(1,len(trace['database_after']['rows'])-len(trace['database_before']['rows']))

    def test_followup_template_contains_literal_empty_filters(self):
        feedback=json_load(HERE.parents[1]/'prompts/hw3/response_feedback_v4.json')
        text=feedback['followup'].format(request='A synthetic query',rules='[]')
        self.assertIn('filters={}',text)

    def test_empty_search_gets_one_native_followup_not_automatic_prefetch(self):
        class EmptySearch(NoSearch):
            def search_adventure(self,args):
                return {'contract_version':'1.0.0','status':'ok','index_id':'a'*64,'results':[]}
        call=lambda q:{'role':'assistant','content':'','tool_calls':[{'function':{'name':'search_adventure','arguments':{'query':q,'filters':{}}}}]}
        model=Scripted([call('first'),final('No evidence'),call('reformulated'),
                        final('{"status":"abstain","answer":"Unknown","citations":[]}')])
        # Both reads are empty, valid data, not process failures.
        case=self.case('guide-04')
        trace=asyncio.run(run_case(case,model,EmptySearch))
        requested=[e for e in trace['events'] if e['event']=='requested']
        self.assertEqual(['first','reformulated'],[e['query'] for e in requested])
        self.assertEqual('final',trace['responses'][0]['stop_reason'])
