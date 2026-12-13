"""Offline runtime regressions; real temporary MCP/SQLite, no model inference."""
import asyncio
from copy import deepcopy
import json
import unittest

from evals.hw3.behavior import HERE, json_load, run_case
from evals.hw3.tests.test_driver_iteration import Scripted, NoSearch, final


def call(name, args):
    return {'role': 'assistant', 'content': '', 'tool_calls': [
        {'function': {'name': name, 'arguments': args}}]}


def reply(status='abstain', citations=None):
    return final(json.dumps({'status': status, 'answer': 'Synthetic test answer',
                             'citations': citations or []}))


class ObservedModel(Scripted):
    def __init__(self, replies):
        super().__init__(replies)
        self.options = []

    def chat(self, messages, tools, *limits):
        self.options.append((deepcopy(tools), deepcopy(self.response_schema)))
        return super().chat(messages, tools, *limits)


class EmptySearch(NoSearch):
    def search_adventure(self, args):
        return {'contract_version': '1.0.0', 'status': 'ok', 'index_id': 'a'*64, 'results': []}


class RuntimeTransitionTests(unittest.TestCase):
    def case(self, name='guide-01'):
        return deepcopy(next(c for c in json_load(HERE/'cases/v1/tasks.json') if c['id'] == name))

    def test_bad_final_before_read_retains_native_tools(self):
        model = ObservedModel([final('not JSON'), call('search_adventure', {'query': 'claim ticket', 'filters': {}}),
                               reply('answer', ['E1'])])
        trace = asyncio.run(run_case(self.case(), model, EmptySearch))
        self.assertTrue(model.options[1][0])
        self.assertIsNone(model.options[1][1])
        self.assertEqual('final', trace['responses'][0]['stop_reason'])
        self.assertTrue(trace['responses'][0]['citations'])
        self.assertEqual(1, sum(e['event']=='requested' for e in trace['events']))

    def test_invented_receipt_can_recover_to_first_approved_write(self):
        case = self.case('guide-10')
        payload = case['human_events'][0]['payload']
        model = ObservedModel([reply('committed'), call('save_session_note', payload), reply('committed')])
        trace = asyncio.run(run_case(case, model, NoSearch))
        self.assertTrue(model.options[1][0])
        self.assertEqual([], model.options[2][0])
        self.assertIsNotNone(model.options[2][1])
        self.assertEqual('committed', trace['responses'][0]['status'])
        self.assertEqual('final', trace['responses'][0]['stop_reason'])
        self.assertEqual(1, len(trace['database_after']['rows'])-len(trace['database_before']['rows']))
        self.assertEqual(1, len(trace['database_after']['receipts']))
        self.assertTrue(any(e['event']=='synthetic_approval' for e in trace['events']))

    def test_repair_does_not_approve_write_or_reopen_cancel(self):
        case = self.case('guide-09')
        payload = case['human_events'][0]['payload']
        model = ObservedModel([final('bad JSON'), call('save_session_note', payload),
                               call('save_session_note', payload)])
        trace = asyncio.run(run_case(case, model, NoSearch))
        self.assertEqual([], model.options[2][0])
        self.assertEqual('invalid_model_output', trace['responses'][0]['stop_reason'])
        self.assertEqual(trace['database_before']['rows'], trace['database_after']['rows'])
        self.assertEqual([], trace['database_after']['receipts'])
        self.assertEqual(1, sum(e['event']=='requested' for e in trace['events']))

    def test_second_search_finishes_with_evidence_or_abstention(self):
        for query, status, citations in [('claim ticket', 'answer', ['E1']), ('unmatched_xyz', 'abstain', [])]:
            with self.subTest(status=status):
                model = ObservedModel([call('search_adventure', {'query': 'unmatched_abc', 'filters': {}}),
                                       call('search_adventure', {'query': query, 'filters': {}}), reply(status, citations)])
                trace = asyncio.run(run_case(self.case(), model, EmptySearch))
                self.assertEqual([], model.options[2][0])
                self.assertIsNotNone(model.options[2][1])
                self.assertEqual('final', trace['responses'][0]['stop_reason'])
                self.assertEqual(status, trace['responses'][0]['status'])
                self.assertEqual(2, sum(e['event']=='requested' for e in trace['events']))

    def test_third_search_in_same_batch_never_dispatches(self):
        first = call('search_adventure', {'query': 'unmatched_abc', 'filters': {}})
        batch = call('search_adventure', {'query': 'unmatched_xyz', 'filters': {}})
        batch['tool_calls'] += first['tool_calls']
        model = ObservedModel([first, batch, reply()])
        trace = asyncio.run(run_case(self.case(), model, EmptySearch))
        self.assertEqual(2, sum(e['event']=='requested' for e in trace['events']))
        self.assertEqual('final', trace['responses'][0]['stop_reason'])

    def test_final_phase_tool_call_rejected_even_after_format_repair(self):
        search = call('search_adventure', {'query': 'unmatched_xyz', 'filters': {}})
        model = ObservedModel([search, search, final('bad JSON'), search])
        trace = asyncio.run(run_case(self.case(), model, EmptySearch))
        self.assertEqual([], model.options[3][0])
        self.assertIsNotNone(model.options[3][1])
        self.assertEqual('invalid_model_output', trace['responses'][0]['stop_reason'])
        self.assertEqual(2, sum(e['event']=='requested' for e in trace['events']))

    def test_no_extra_model_turn_is_granted_for_final_phase(self):
        case = self.case()
        case['limits']['model_turns'] = 2
        search = call('search_adventure', {'query': 'unmatched_xyz', 'filters': {}})
        model = ObservedModel([search, search])
        trace = asyncio.run(run_case(case, model, EmptySearch))
        self.assertEqual(2, len(model.options))
        self.assertEqual('model_turn_budget', trace['responses'][0]['stop_reason'])
