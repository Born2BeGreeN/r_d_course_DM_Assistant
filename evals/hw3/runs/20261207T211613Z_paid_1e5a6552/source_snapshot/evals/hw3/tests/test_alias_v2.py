import unittest
from evals.hw3.build_gold_v2 import ALIASES, build
from evals.hw3.scorer import matches
from hw3.presentation import one_sentence, partial_findings

class AliasReviewTests(unittest.TestCase):
    def test_host_date_resolution_overrides_wrong_model_choice(self):
        import asyncio
        from evals.hw3.tests.test_evaluator import CASES,NativeFixture,Scripted,tool,final
        from evals.hw3.behavior import run_case
        rule='redwater.lost-property-chest.opening'
        calls=[tool('search_adventure',{'query':'Redwater lost-property chest','filters':{}}),
               tool('search_adventure',{'query':'Redwater chest','filters':{},'rule_id':rule}),
               final('answer','The latest always applies.',
                     ['overlay:hw3-redwater-chest-r1','overlay:hw3-redwater-chest-r2'])]
        for suffix,expected in [('before','second bell'),('after','third bell'),('too_early',None)]:
            trace=asyncio.run(run_case(CASES['guide-19-'+suffix],Scripted(*calls),NativeFixture))
            response=trace['responses'][0]
            self.assertEqual('final',response['stop_reason'])
            if expected: self.assertIn(': '+expected,response['answer'])
            else: self.assertEqual('abstain',response['status'])
            self.assertEqual(2,len(response['citations']))
            self.assertTrue(any(e['event']=='host_rule_resolution' for e in trace['events']))

    def test_aliases_reject_wrong_color_and_direction(self):
        location=ALIASES['західн.*пристан|west landing']
        color=ALIASES['син.*дош|blue tide board']
        self.assertTrue(matches('на західному причалі',[location]))
        self.assertFalse(matches('на східному причалі',[location]))
        self.assertTrue(matches('за блакитним табло',[color]))
        self.assertFalse(matches('за червоним табло',[color]))

    def test_only_fact_aliases_change(self):
        import json
        from evals.hw3.build_gold_v2 import HERE
        old=json.loads((HERE/'gold/v1/expectations.json').read_text(encoding='utf8'))
        for a,b in zip(old,build()):
            a.pop('facts'); b.pop('facts')
            self.assertEqual(a,b)

    def test_style_retains_facts_and_partial_scope(self):
        answer=one_sentence('Квитанція за дошкою. Дошка синя. Місце — west landing.')
        self.assertEqual('Квитанція за дошкою; Дошка синя; Місце — west landing.',answer)
        self.assertIsNone(partial_findings({'x':{'scope':'B','spans':['private']}},'A'))
