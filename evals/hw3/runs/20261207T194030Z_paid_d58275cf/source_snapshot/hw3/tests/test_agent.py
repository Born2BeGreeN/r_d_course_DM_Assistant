import json
import unittest
import time
from copy import deepcopy
from unittest.mock import Mock

from hw3.agent import Agent, Limits, timed, native_tools
from hw3.model import ModelError


def final(text='Вітаю! Чим допомогти?', citations=None, action='answer'):
    return {'message': {'role': 'assistant', 'content': json.dumps(
        {'action': action, 'answer': text, 'citations': citations or []})},
        'prompt_eval_count': 30, 'eval_count': 20}


def calls(*queries, name='search_adventure'):
    return {'message': {'role': 'assistant', 'thinking': 'SECRET_REASONING',
                        'tool_calls': [{'function': {'name': name, 'arguments': {'query': q, 'filters': {}}}}
                                       for q in queries]}}


def result(empty=False):
    return {'contract_version': '1.0.0', 'status': 'ok', 'index_id': 'a'*64, 'results': [] if empty else [
        {'chunk_id': 'chunk_fixture', 'document_id': 'fixture', 'title': 'Fixture', 'version': '1',
         'excerpt': 'Synthetic fixture: square means freight.', 'excerpt_truncated': False,
         'locator': {'source_type': 'html', 'source_path': 'fixture.html', 'pages': [],
                     'sections': [{'section': 'Ledger', 'anchor': 'ledger'}]}}]}


class ScriptedAdapter:
    identity = {'tag': 'scripted-offline', 'digest': 'fixture'}
    def __init__(self, responses):
        self.responses = iter(responses)
        self.seen = []

    def chat(self, messages, tools, max_output, context, timeout):
        self.seen.append(json.loads(json.dumps(messages)))
        value = next(self.responses)
        if isinstance(value, Exception):
            raise value
        return value


class AgentTests(unittest.TestCase):
    def test_separate_post_tool_budget_and_compact_feedback(self):
        model = ScriptedAdapter([calls('x'), final('Знайдено.', ['chunk_fixture'])])
        original_chat = model.chat
        caps = []
        def capture(messages, tools, max_output, context, timeout):
            caps.append(max_output)
            return original_chat(messages, tools, max_output, context, timeout)
        model.chat = capture
        output = Agent(model, Mock(return_value=result()),
                       Limits(final_output_tokens=1536, final_model_timeout=105), feedback='compact_v1').run('Пошук')
        self.assertEqual(caps, [768, 1536])
        self.assertEqual(output['stop_reason'], 'answer')
        self.assertEqual(json.loads(model.seen[1][-1]['content'])['view_version'], 'compact_v1')
        self.assertIn('fixture.html', output['answer'])
        turns = [e for e in output['events'] if e['event'] == 'turn']
        self.assertEqual(turns[1]['reserved_output'], 1536)
        ceiling = turns[0]['charged_tokens']
        short_model = ScriptedAdapter([calls('x')])
        limited = Agent(short_model, Mock(return_value=result()),
                        Limits(token_ceiling=ceiling, final_output_tokens=1536), feedback='compact_v1').run('Пошук')
        self.assertEqual(limited['stop_reason'], 'token_budget')
        self.assertEqual(len(short_model.seen), 1)

    def test_citation_to_omitted_hit_rejected(self):
        full = result()
        for i in range(3):
            hit = deepcopy(full['results'][0]); hit['chunk_id'] = f'chunk_extra{i}'
            full['results'].append(hit)
        output = Agent(ScriptedAdapter([calls('x'), final('Факт', ['chunk_extra2'])]),
                       Mock(return_value=full), feedback='compact_v1').run('Пошук')
        self.assertEqual(output['stop_reason'], 'invalid_final')

    def test_compact_prompt_preserves_tool_contract_and_no_tool_choice(self):
        self.assertEqual(native_tools('v1')[0]['function']['parameters'],
                         native_tools('v2')[0]['function']['parameters'])
        model = ScriptedAdapter([final()]); search = Mock()
        output = Agent(model, search, prompt_version='v2').run('Привіт')
        search.assert_not_called()
        self.assertEqual(output['stop_reason'], 'answer')
        self.assertEqual(output['events'][-1]['prompt_version'], 'v2')
        self.assertEqual(len(output['events'][-1]['prompt_sha256']), 64)

    def test_compact_budget_exhaustion_preserves_supported_partial(self):
        output = Agent(ScriptedAdapter([calls('one', 'two')]), Mock(return_value=result()),
                       Limits(tool_attempts=1), prompt_version='v2').run('Пошук')
        self.assertEqual(output['stop_reason'], 'tool_attempt_budget')
        self.assertIn('chunk_fixture', output['answer'])
        self.assertIn('Невідомо', output['answer'])

    def test_prompt_selection_is_allowlisted(self):
        with self.assertRaises(ValueError):
            Agent(ScriptedAdapter([]), Mock(), prompt_version='../v1')

    def test_hard_timeout_does_not_wait_for_slow_adapter(self):
        start = time.monotonic()
        with self.assertRaises(TimeoutError):
            timed(lambda: time.sleep(0.4), 0.01)
        self.assertLess(time.monotonic()-start, 0.3)

    def test_late_tool_is_not_accepted_as_evidence(self):
        now = [0]
        def search(*args):
            now[0] = 3
            return result()
        output = Agent(ScriptedAdapter([calls('x'), final(action='abstain')]), search,
                       Limits(tool_timeout=1), clock=lambda: now[0]).run('Пошук')
        self.assertEqual(output['events'][1]['outcome'], 'TOOL_TIMEOUT')
        self.assertEqual(output['evidence_ids'], [])

    def test_no_tool(self):
        search = Mock()
        output = Agent(ScriptedAdapter([final()]), search).run('Привіт')
        search.assert_not_called()
        self.assertEqual(output['stop_reason'], 'answer')

    def test_one_tool_roundtrip_and_sanitized_events(self):
        model = ScriptedAdapter([calls('private user query'), final('Квадрат означає вантаж.', ['chunk_fixture'])])
        search = Mock(return_value=result())
        output = Agent(model, search).run('request secret')
        self.assertEqual(output['stop_reason'], 'answer')
        self.assertEqual(model.seen[1][-1]['role'], 'tool')
        self.assertIn('chunk_fixture', model.seen[1][-1]['content'])
        logged = json.dumps(output['events'])
        for secret in ('private user query', 'request secret', 'SECRET_REASONING', 'Synthetic fixture'):
            self.assertNotIn(secret, logged)

    def test_reformulated_search(self):
        model = ScriptedAdapter([calls('first'), calls('reformulated'), final('Знайдено.', ['chunk_fixture'])])
        search = Mock(side_effect=[result(True), result()])
        output = Agent(model, search).run('Досліди')
        self.assertEqual(search.call_count, 2)
        self.assertEqual(search.call_args_list[1].args[0]['query'], 'reformulated')
        self.assertEqual(output['stop_reason'], 'answer')

    def test_zero_dispatch_when_token_budget_exhausted(self):
        model = ScriptedAdapter([]); search = Mock()
        output = Agent(model, search, Limits(token_ceiling=1)).run('Привіт')
        self.assertEqual(output['stop_reason'], 'token_budget')
        self.assertFalse(model.seen); search.assert_not_called()

    def test_multiple_calls_count_individually_and_partial_supported(self):
        search = Mock(return_value=result())
        output = Agent(ScriptedAdapter([calls('one', 'two', 'three')]), search,
                       Limits(tool_attempts=1)).run('Пошук')
        self.assertEqual(search.call_count, 1)
        self.assertEqual(output['stop_reason'], 'tool_attempt_budget')
        self.assertIn('chunk_fixture', output['answer'])
        self.assertIn('Невідомо', output['answer'])
        self.assertLessEqual(len(output['answer']), 4000)

    def test_repeated_search_stops_at_model_turn_limit(self):
        output = Agent(ScriptedAdapter([calls('one'), calls('one')]), Mock(return_value=result()),
                       Limits(model_turns=2)).run('Пошук')
        self.assertEqual(output['stop_reason'], 'model_turn_budget')

    def test_retry_consumes_turn_and_tokens(self):
        model = ScriptedAdapter([ModelError('secret'), final()])
        output = Agent(model, Mock(), Limits(model_turns=1)).run('Привіт')
        self.assertEqual(output['stop_reason'], 'model_turn_budget')
        self.assertGreater(output['events'][-1]['charged_tokens'], 0)
        self.assertNotIn('secret', json.dumps(output['events']))

    def test_write_disabled_and_counts_attempt(self):
        search = Mock()
        output = Agent(ScriptedAdapter([calls('write', name='save_session_note'), final(action='abstain')]), search).run('Запиши')
        search.assert_not_called()
        self.assertEqual(output['events'][1]['outcome'], 'TOOL_DISABLED')
        self.assertEqual(output['events'][-1]['tool_attempts'], 1)

    def test_clarify_and_abstain(self):
        for action in ('clarify', 'abstain'):
            output = Agent(ScriptedAdapter([final('Уточніть пригоду.', action=action)]), Mock()).run('Де вежа?')
            self.assertEqual(output['stop_reason'], action)

    def test_deadline_discards_late_model(self):
        now = [0]
        model = ScriptedAdapter([final()])
        chat = model.chat
        def late(*args):
            now[0] = 10
            return chat(*args)
        model.chat = late
        output = Agent(model, Mock(), Limits(deadline=1), clock=lambda: now[0]).run('Привіт')
        self.assertEqual(output['stop_reason'], 'overall_deadline')

    def test_reserved_output_context_and_final_length(self):
        output = Agent(ScriptedAdapter([]), Mock(), Limits(context_tokens=100)).run('Привіт')
        self.assertEqual(output['stop_reason'], 'context_budget')
        output = Agent(ScriptedAdapter([final('x'*3001)]), Mock()).run('Привіт')
        self.assertEqual(output['stop_reason'], 'invalid_final')

    def test_unseen_citation_rejected(self):
        output = Agent(ScriptedAdapter([final('Факт', ['chunk_invented'])]), Mock()).run('Пошук')
        self.assertEqual(output['stop_reason'], 'invalid_final')

    def test_invalid_attempt_and_timeout_count(self):
        bad = calls('x'*2001)
        search = Mock(side_effect=TimeoutError())
        output = Agent(ScriptedAdapter([bad, calls('valid'), final(action='abstain')]), search).run('Пошук')
        self.assertEqual(search.call_count, 2)
        self.assertEqual(output['events'][-1]['tool_attempts'], 3)


if __name__ == '__main__':
    unittest.main()
