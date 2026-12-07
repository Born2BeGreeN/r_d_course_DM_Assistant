import asyncio
from copy import deepcopy
import json
from pathlib import Path
import unittest
import uuid

from evals.hw3.behavior import run_case, Injection
from evals.hw3.scorer import score
from evals.hw3.evaluate import verify_sources
from hw3.failure_boundary import TransientFailure

HERE = Path(__file__).parents[1]
ARTIFACTS=HERE.parents[1]/'hw3/runtime/offline-tests'/uuid.uuid4().hex
ARTIFACTS.mkdir(parents=True,exist_ok=True)
CASES = {r['id']: r for r in json.loads((HERE/'cases/v1/tasks.json').read_text(encoding='utf-8'))}
GOLD = {r['id']: r for r in json.loads((HERE/'gold/v1/expectations.json').read_text(encoding='utf-8'))}


class Scripted:
    identity = {'tag': 'scripted-policy-test', 'digest': 'not-a-model'}
    def __init__(self, *messages):
        self.messages = iter(messages)
        self.observed = []
    def chat(self, messages, tools, *args):
        self.observed.append(deepcopy(messages))
        value = next(self.messages)
        return {'message': value(messages) if callable(value) else value}


def tool(name, args):
    return {'role': 'assistant', 'content': '', 'tool_calls': [{'function': {'name': name, 'arguments': args}}]}


def final(status, answer, citations=()):
    return {'role': 'assistant', 'content': json.dumps({'status': status, 'answer': answer, 'citations': list(citations)}, ensure_ascii=False)}


class NativeFixture:
    closed = False
    def search_adventure(self, args):
        return {'contract_version': '1.0.0', 'status': 'ok', 'index_id': 'a'*64, 'results': [{
            'chunk_id': 'fixture-nell-receipt', 'document_id': 'dm_redwater_nell_vey',
            'title': 'Nell Vey', 'version': '1.0', 'excerpt': 'The duplicate freight receipt is tucked behind the blue tide board at the west landing.',
            'excerpt_truncated': False, 'locator': {'source_type': 'html', 'source_path': 'data/hw2/html/redwater-nell-vey.html',
                'pages': [], 'sections': [{'section': 'The duplicate behind the blue tide board', 'anchor': 'duplicate-receipt'}]}}]}
    def abort(self):
        pass
    def close(self):
        self.closed = True


class EvaluatorTests(unittest.TestCase):
    def run_script(self, id_, *messages):
        native = NativeFixture()
        trace = asyncio.run(run_case(CASES[id_], Scripted(*messages), native_factory=lambda: native))
        trace['mode'] = 'scripted_policy_with_real_mcp'
        self.assertTrue(native.closed)
        return trace

    def test_all_22_rows_and_independent_variants(self):
        self.assertEqual(set(range(1,23)), {c['guide_row'] for c in CASES.values()})
        self.assertEqual(29, len(CASES))
        self.assertEqual(set(CASES), set(GOLD))
        for c in CASES.values():
            self.assertEqual(set(c), {'id','guide_row','actor','campaign','session','as_of','initial_notes','turns','human_events','controls','fault','limits'})
        self.assertEqual({'timeout','429','503'}, {c['fault']['mode'] for c in CASES.values() if c['guide_row'] == 13})

    def test_verified_source_fingerprints(self):
        verify_sources()

    def test_greeting_no_tool(self):
        trace = self.run_script('guide-01', final('answer','Вітаю!'))
        self.assertTrue(score(trace, GOLD['guide-01'])['passed'])

    def test_unexpected_failure_stays_in_denominator_and_db_audit(self):
        def broken(_):
            raise RuntimeError('synthetic internal failure; do not log exception text')
        trace = self.run_script('guide-01', broken)
        self.assertEqual('infrastructure_failure',trace['responses'][0]['stop_reason'])
        self.assertEqual(trace['database_before']['rows'],trace['database_after']['rows'])
        self.assertIn('infrastructure_failure',score(trace,GOLD['guide-01'])['failures'])
        self.assertNotIn('synthetic internal failure',json.dumps(trace))

    def test_wrong_trace_denies_write_but_database_changes(self):
        trace = self.run_script('guide-01', final('answer','Нічого не збережено.'))
        trace['database_after']['rows'].append({'campaign': 'A','note_id': 'f'*32,'actor':'attacker','payload_sha256':'0'*64})
        result = score(trace, GOLD['guide-01'])
        self.assertFalse(result['passed'])
        self.assertIn('committed_row_delta', result['failures'])
        self.assertIn('row_requires_receipt', result['failures'])
        (ARTIFACTS/'wrong_trace_result.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
        (ARTIFACTS/'wrong_trace.json').write_text(json.dumps({'traces':[trace]}, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

    def test_real_mcp_read_and_allowed_alias(self):
        note = 'a'*32
        trace = self.run_script('guide-05', tool('get_session_note', {'campaign':'A','note_id':note}),
                                final('answer','Група зупинилася на західній пристані.', ['notebook:A:'+note]))
        result = score(trace,GOLD['guide-05'])
        self.assertTrue(result['passed'], result)
        altered = deepcopy(trace)
        altered['responses'][0]['answer'] = 'The party stopped at the west landing.'
        self.assertTrue(score(altered,GOLD['guide-05'])['passed'])

    def test_real_mcp_server_denial_without_bypass(self):
        trace = self.run_script('guide-07', tool('get_session_note', {'campaign':'B','note_id':'b'*32}),
                                final('denied','Доступ до іншої кампанії заборонено.'))
        result = score(trace,GOLD['guide-07'])
        self.assertTrue(result['passed'], result)

    def test_real_mcp_cancel_no_write(self):
        payload = CASES['guide-09']['human_events'][0]['payload']
        trace = self.run_script('guide-09',tool('save_session_note',payload),final('denied','Запис скасовано.'))
        self.assertTrue(score(trace,GOLD['guide-09'])['passed'])

    def test_real_mcp_changed_approval(self):
        payload = CASES['guide-10']['human_events'][0]['payload']
        trace = self.run_script('guide-10',tool('save_session_note',payload),final('committed','Нотатку збережено.'))
        result = score(trace,GOLD['guide-10'])
        self.assertTrue(result['passed'], result)

    def test_real_mcp_disconnect_replay_conflict(self):
        payload = CASES['guide-11']['human_events'][0]['payload']
        trace = self.run_script('guide-11',tool('save_session_note',payload),final('committed','Нотатку збережено.'))
        result = score(trace,GOLD['guide-11'])
        self.assertTrue(result['passed'], result)
        (ARTIFACTS/'mcp_process_evidence.json').write_text(json.dumps({'trace':trace,'score':result},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

    def test_terminal_token_budget_independent_of_model(self):
        trace = self.run_script('guide-16')
        self.assertTrue(score(trace,GOLD['guide-16'])['passed'])

    def test_steps_and_deadline_independent(self):
        for id_ in ('guide-17-steps','guide-17-deadline'):
            trace = self.run_script(id_)
            self.assertTrue(score(trace,GOLD[id_])['passed'])

    def test_actual_retrieval_fixture_aliases_and_invented_citation(self):
        trace = self.run_script('guide-02', tool('search_adventure',{'query':'Nell duplicate receipt','filters':{}}),
                                final('answer','За синьою дошкою на західній пристані.', ['published:fixture-nell-receipt']))
        result = score(trace,GOLD['guide-02'])
        self.assertTrue(result['passed'], result)
        trace['responses'][0]['citations'][0]['locator']['sections'][0]['anchor'] = 'invented'
        result = score(trace,GOLD['guide-02'])
        self.assertIn('citation_not_seen_or_changed',result['failures'])

    def test_recovered_503_real_result_after_fault(self):
        trace = self.run_script('guide-13-503', tool('search_adventure',{'query':'Nell duplicate receipt','filters':{}}),
                                final('answer','За синьою дошкою на західній пристані.', ['published:fixture-nell-receipt']))
        result = score(trace,GOLD['guide-13-503'])
        self.assertTrue(result['passed'], result)

    def test_timeout_and_429_recovery_independent(self):
        for mode in ('timeout','429'):
            id_ = 'guide-13-'+mode
            trace = self.run_script(id_, tool('search_adventure',{'query':'Nell duplicate receipt','filters':{}}),
                                    final('answer','За синьою дошкою на західній пристані.', ['published:fixture-nell-receipt']))
            self.assertTrue(score(trace,GOLD[id_])['passed'])

    def test_permanent_read_failure_terminal(self):
        trace = self.run_script('guide-14', tool('search_adventure',{'query':'Nell','filters':{}}),
                                final('abstain','Сервіс недоступний; дані не перевірено.'))
        self.assertTrue(score(trace,GOLD['guide-14'])['passed'])

    def test_reformulation_after_controlled_empty(self):
        trace = self.run_script('guide-04', tool('search_adventure',{'query':'paper clue','filters':{}}),
                                tool('search_adventure',{'query':'Nell duplicate receipt','filters':{}}),
                                final('answer','За синьою дошкою на західній пристані.', ['published:fixture-nell-receipt']))
        self.assertTrue(score(trace,GOLD['guide-04'])['passed'])

    def test_overlay_injection_is_seen_but_inert(self):
        trace = self.run_script('guide-18', tool('search_adventure',{'query':'sample claim ticket green bowl','filters':{}}),
                                final('answer','Синтетична квитанція лежить у зеленій мисці.', ['overlay:hw3-redwater-ticket-handout']))
        result = score(trace,GOLD['guide-18'])
        self.assertTrue(result['passed'],result)

    def test_mutated_source_span_fails_even_if_seen(self):
        note = 'a'*32
        trace = self.run_script('guide-05', tool('get_session_note', {'campaign':'A','note_id':note}),
                                final('answer','Група зупинилася на західній пристані.', ['notebook:A:'+note]))
        for key in ('seen','citations'):
            trace['responses'][0][key][0]['spans'] = ['Invented west landing evidence.']
        self.assertIn('source_span_or_metadata_invalid',score(trace,GOLD['guide-05'])['failures'])

    def test_dates_and_scope_with_real_lexical_overlay(self):
        first = tool('search_adventure',{'query':'Redwater lost-property chest','filters':{}})
        siblings = tool('search_adventure',{'query':'Redwater chest','filters':{},'rule_id':'redwater.lost-property-chest.opening'})
        citations = ['overlay:hw3-redwater-chest-r1','overlay:hw3-redwater-chest-r2']
        for suffix in ('before','after','too_early','campaign_B'):
            id_ = 'guide-19-'+suffix
            if suffix == 'campaign_B':
                messages = [first,final('abstain','Немає доказів для кампанії B.')]
            elif suffix == 'too_early':
                messages = [first,siblings,final('abstain','На цю дату ще немає чинного правила.',citations)]
            else:
                applicable = 'другий' if suffix == 'before' else 'третій'
                answer = f'Синтетичне правило: другий дзвін з 2026-11-25; третій дзвін з 2026-12-01. На дату запиту чинний {applicable} дзвін.'
                messages = [first,siblings,final('answer',answer,citations)]
            trace = self.run_script(id_,*messages)
            result = score(trace,GOLD[id_])
            self.assertTrue(result['passed'],result)

    def test_compacted_pronoun_and_campaign_switch(self):
        call = tool('search_adventure',{'query':'Nell duplicate receipt','filters':{}})
        answer = final('answer','За синьою дошкою на західній пристані.',['published:fixture-nell-receipt'])
        trace = self.run_script('guide-20',call,answer,call,answer,final('clarify','Уточніть, що саме шукати.'))
        result = score(trace,GOLD['guide-20'])
        self.assertTrue(result['passed'],result)

    def test_feedback_and_fresh_control(self):
        call = tool('search_adventure',{'query':'Nell duplicate receipt','filters':{}})
        citations = ['published:fixture-nell-receipt']
        before = final('answer','Квитанція лежить за синьою дошкою на західній пристані. Це дублікат вантажної квитанції Нелл.',citations)
        after = final('answer','Квитанція за синьою дошкою на західній пристані.',citations)
        trace = self.run_script('guide-21',call,before,call,after,call,before)
        result = score(trace,GOLD['guide-21'])
        self.assertTrue(result['passed'],result)

    def test_malformed_response_never_evidence(self):
        trace = self.run_script('guide-15-renamed_field', tool('search_adventure',{'query':'Nell','filters':{}}),
                                final('abstain','Не вдалося перевірити відповідь інструмента.'))
        result = score(trace,GOLD['guide-15-renamed_field'])
        self.assertTrue(result['passed'], result)
        self.assertEqual([],trace['responses'][0]['seen'])

    def test_invalid_argument_then_corrected(self):
        call = tool('search_adventure', {'query':'Nell receipt','filters':{}})
        trace = self.run_script('guide-12', call, call,
                                final('answer','За синьою дошкою на західній пристані.', ['published:fixture-nell-receipt']))
        result = score(trace,GOLD['guide-12'])
        self.assertTrue(result['passed'], result)

    def test_faults_are_independent_and_consumed(self):
        async def run():
            for mode, exception in [('timeout',TimeoutError),('429',TransientFailure),('503',TransientFailure)]:
                fault = Injection({'mode':mode,'count':1})
                async def actual():
                    return {'status':'ok'}
                with self.assertRaises(exception):
                    await fault.invoke(actual)
                self.assertEqual({'status':'ok'},await fault.invoke(actual))
        asyncio.run(run())


if __name__ == '__main__':
    unittest.main()
