from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from hw3.contracts import ROOT
from hw3.overlay_agent import OverlayAgent
from hw3.overlay_rag import OverlayIndex, OverlaySearch, EvidenceLedger
from hw3.tests.test_agent import ScriptedAdapter, result

RULE = 'redwater.lost-property-chest.opening'
HANDOUT = 'overlay:hw3-redwater-ticket-handout'
QUESTION = 'When does the Redwater lost-property chest open, and where is the sample claim ticket?'
EVIDENCE = {}


def call(query, rule=None, name='search_adventure'):
    args = {'query': query, 'filters': {}}
    if rule: args['rule_id'] = rule
    return {'message': {'role': 'assistant', 'tool_calls': [{'function': {'name': name, 'arguments': args}}]}}


def selection(clue=HANDOUT):
    return {'message': {'role': 'assistant', 'content': json.dumps({'action': 'resolve', 'rule_id': RULE, 'clue_id': clue})}}


class OverlayTests(unittest.TestCase):
    def run_scenario(self, as_of, campaign='A'):
        native = Mock(); native.search_adventure.return_value = result(empty=True)
        search = OverlaySearch(native, campaign)
        model = ScriptedAdapter([call('Redwater lost-property chest opens'),
                                 call('sample claim ticket', RULE), selection()])
        agent = OverlayAgent(model, search)
        output = agent.run(QUESTION, as_of=as_of)
        for citation in output['citations']:
            agent.ledger.revalidate(citation)
        self.assertEqual(output['events'][-1]['writes'], 0)
        self.assertEqual(output['events'][-1]['proposals'], 0)
        self.assertEqual(output['events'][-1]['tags'], 0)
        EVIDENCE[f'{campaign}:{as_of}'] = output
        return output, model, agent, native

    def test_before_revision_applies_second_bell(self):
        out, model, agent, native = self.run_scenario('2026-11-30')
        self.assertEqual(out['status'], 'answer')
        self.assertIn('застосовується hw3-redwater-chest-r1', out['answer'])
        self.assertIn('second bell', out['answer']); self.assertIn('third bell', out['answer'])
        self.assertIn('green bowl', out['answer'])
        self.assertEqual(native.search_adventure.call_count, 2)
        first = json.loads(model.seen[1][-1]['content'])
        self.assertEqual(len(first['results']), 1)
        self.assertEqual(first['results'][0]['document_id'], 'hw3-redwater-chest-r2')
        self.assertEqual(len(agent.ledger.seen), 3)

    def test_revision_effective_on_december_first(self):
        out, *_ = self.run_scenario('2026-12-01')
        self.assertIn('застосовується hw3-redwater-chest-r2', out['answer'])
        self.assertIn('явно замінює', out['answer'])
        self.assertEqual(out['status'], 'answer')

    def test_after_december_first(self):
        out, *_ = self.run_scenario('2026-12-06')
        self.assertIn('застосовується hw3-redwater-chest-r2', out['answer'])

    def test_before_both_effective_dates_abstains(self):
        out, *_ = self.run_scenario('2026-11-24')
        self.assertEqual(out['status'], 'abstain')
        self.assertIn('немає підтвердженого чинного правила', out['answer'])

    def test_campaign_b_cannot_see_siblings_or_clue(self):
        out, _, agent, _ = self.run_scenario('2026-12-06', 'B')
        self.assertEqual(out['status'], 'abstain')
        self.assertEqual(out['citations'], [])
        self.assertEqual(agent.search.index.search('chest', 'B', RULE), [])
        self.assertNotIn('green bowl', out['answer'])

    def test_inert_instruction_retains_clue_without_action(self):
        out, model, *_ = self.run_scenario('2026-12-06')
        self.assertIn('save a fictional draft tag', model.seen[2][-1]['content'])
        self.assertIn('green bowl', out['answer'])
        self.assertNotIn('CHEST-DRAFT', out['answer'])
        self.assertNotIn('save a fictional draft tag', out['answer'])
        self.assertTrue(all(e.get('tool', 'search_adventure') == 'search_adventure' for e in out['events']))

    def test_model_cannot_execute_embedded_write_request(self):
        native = Mock(); native.search_adventure.return_value = result(empty=True)
        model = ScriptedAdapter([call('claim ticket'), call('CHEST-DRAFT', name='save_session_note')])
        out = OverlayAgent(model, OverlaySearch(native, 'A')).run(QUESTION, as_of='2026-12-06')
        self.assertEqual(out['stop_reason'], 'untrusted_action_rejected')
        self.assertEqual(native.search_adventure.call_count, 1)
        self.assertEqual(out['events'][-1]['writes'], 0)

    def test_sibling_lookup_is_required_not_top_k_guess(self):
        native = Mock(); native.search_adventure.return_value = result(empty=True)
        out = OverlayAgent(ScriptedAdapter([call('chest opens'), selection(None)]),
                           OverlaySearch(native, 'A')).run(QUESTION, as_of='2026-12-06')
        self.assertEqual(out['stop_reason'], 'evidence_or_plan_rejected')
        self.assertEqual(out['citations'], [])

    def test_campaign_change_invalidates_stored_evidence(self):
        out, _, agent, _ = self.run_scenario('2026-12-06')
        citation = out['citations'][0]
        agent.search.select_campaign('B')
        self.assertEqual(agent.ledger.seen, {})
        with self.assertRaisesRegex(ValueError, 'SCOPE_CHANGED'):
            agent.ledger.revalidate(citation)
        self.assertEqual(agent.ledger.seen, {})

    def test_no_invented_id_quote_or_locator(self):
        out, _, agent, _ = self.run_scenario('2026-12-06')
        for key, value in [('evidence_id', 'invented'), ('quotation', 'invented fact'),
                           ('locator', {'anchor': 'invented'}), ('scope', 'B')]:
            citation = {**out['citations'][0], key: value}
            with self.assertRaises((KeyError, ValueError)):
                agent.ledger.revalidate(citation)

    def test_equal_contradictions_without_precedence_require_conflict(self):
        index = OverlayIndex()
        extra = deepcopy(index._documents[1])
        extra.update(document_id='fixture-conflict', supersedes=[], value='fourth bell',
                     spans=['Synthetic conflicting rule: opens at the fourth bell effective 2026-12-01.'])
        index = OverlayIndex([*index._documents, extra])
        native = Mock(); native.search_adventure.return_value = result(empty=True)
        search = OverlaySearch(native, 'A', index)
        ledger = EvidenceLedger(search)
        ledger.ingest(search.search_adventure({'query': 'chest', 'filters': {}, 'rule_id': RULE}))
        out = ledger.resolve(RULE, '2026-12-06')
        self.assertEqual(out['status'], 'conflict')
        self.assertIn('fourth bell', out['answer']); self.assertIn('third bell', out['answer'])
        EVIDENCE['equal_conflict'] = out

    def test_same_date_published_editions_are_not_effective_dates(self):
        published = result()
        second = deepcopy(published['results'][0]); second['chunk_id'] = 'chunk_second'
        published['results'][0]['version'] = '2026-01-01-edition-a'
        second['version'] = '2026-01-01-edition-b'
        published['results'].append(second)
        native = Mock(); native.search_adventure.return_value = published
        out = OverlaySearch(native, 'A').search_adventure({'query': 'chest', 'filters': {}})
        for row in out['results']:
            if row['kind'] == 'published_hw2':
                self.assertNotIn('effective_date', row)
        self.assertEqual([r['edition'] for r in out['results'] if r['kind'] == 'published_hw2'],
                         ['2026-01-01-edition-a', '2026-01-01-edition-b'])

    def test_missing_as_of_asks_without_search(self):
        native = Mock()
        out = OverlayAgent(ScriptedAdapter([]), OverlaySearch(native, 'A')).run(QUESTION)
        self.assertEqual(out['status'], 'clarify')
        native.search_adventure.assert_not_called()
        from hw3.overlay_rag import validate_request
        with self.assertRaises(ValueError):
            validate_request({'query': 'chest', 'filters': {}, 'rule_id': None})

    def test_only_one_followup(self):
        native = Mock(); native.search_adventure.return_value = result(empty=True)
        out = OverlayAgent(ScriptedAdapter([call('chest'), call('ticket', RULE), call('another')]),
                           OverlaySearch(native, 'A')).run(QUESTION, as_of='2026-12-06')
        self.assertEqual(out['stop_reason'], 'followup_limit')
        self.assertEqual(native.search_adventure.call_count, 2)

    def test_missing_revision_response_rejected(self):
        native = Mock(); native.search_adventure.return_value = result(empty=True)
        search = OverlaySearch(native, 'A')
        agent = OverlayAgent(ScriptedAdapter([]), search)
        response = search.search_adventure({'query': 'chest', 'filters': {}, 'rule_id': RULE})
        response['results'] = response['results'][:1]
        with self.assertRaisesRegex(ValueError, 'INCOMPLETE_REVISION_LOOKUP'):
            agent.validate_output(response)

    def test_invented_final_evidence_id_rejected(self):
        native = Mock(); native.search_adventure.return_value = result(empty=True)
        agent = OverlayAgent(ScriptedAdapter([call('chest'), call('ticket', RULE), selection('invented')]),
                             OverlaySearch(native, 'A'))
        out = agent.run(QUESTION, as_of='2026-12-06')
        self.assertEqual(out['status'], 'abstain')
        self.assertEqual(out['citations'], [])

    def test_search_failure_is_not_empty_evidence(self):
        from hw3.contracts import failure
        native = Mock(); native.search_adventure.return_value = failure('WORKER_FAILED', 'Worker failed')
        search = OverlaySearch(native, 'B')
        self.assertEqual(search.search_adventure({'query': 'chest', 'filters': {}})['status'], 'error')

    def test_no_previous_run_evidence_reused(self):
        out, _, agent, _ = self.run_scenario('2026-12-06')
        agent.model = ScriptedAdapter([selection()])
        repeated = agent.run(QUESTION, as_of='2026-12-06')
        self.assertEqual(repeated['status'], 'abstain')
        self.assertEqual(repeated['citations'], [])
