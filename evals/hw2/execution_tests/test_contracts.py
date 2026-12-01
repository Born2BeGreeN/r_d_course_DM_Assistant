"""Synthetic contract regression checks, never quality measurements."""
import json
import unittest
from unittest.mock import patch
from hw2.answer_v5 import answer, spans
from hw2.contracts import request
from evals.hw2.judge.binary_v3 import evaluate, payload, Verdict
from evals.hw2.judge.faithfulness_v2 import partition, evaluate as faithful
from evals.hw2.scoring_tests.test_scorers import sample, provider
from evals.hw2.scorers import structure


class Contracts(unittest.TestCase):
    def answer(self, outputs):
        r,_=sample();r['packed_context'][0]['raw_sha256']='fixture';p=provider(outputs)
        with patch('hw2.answer_v5.pack',return_value=(r['packed_context'],r['packing'])):
            result=answer(r['question'],r['packed_context'],r['filters'],p)
        return result

    def test_source_offsets_unicode(self):
        text='Heading\nÉlodie guards gate 12. Keep it locked; do not open it.'
        for s in spans([dict(chunk_id='a',text=text)]):
            self.assertEqual(text[s['start']:s['end']],s['text'])

    def test_exact_selected_citation(self):
        r=self.answer([dict(selections=['s1']),dict(supported=True,relevant=True,atomic=True,names_preserved=True,reason="Fixture verdict")])
        self.assertEqual(r['decision'],'answered');self.assertTrue(structure(r)['valid'])
        self.assertEqual(r['claims'][0]['text'],'The gate is locked.')

    def test_unknown_span_is_execution_error(self):
        r=self.answer([dict(selections=['invented']),dict(selections=['invented'])])
        self.assertTrue(r['execution_error']);self.assertEqual(len(r['calls']),2)

    def test_quote_match_does_not_override_semantic_rejection(self):
        r=self.answer([dict(selections=['s1']),dict(supported=False,relevant=True,atomic=True,names_preserved=True,reason="Fixture verdict")])
        self.assertEqual(r['claims'],[]);self.assertEqual(r['decision'],'insufficient_evidence')
        self.assertNotIn('execution_error',r)

    def test_missing_provider_never_becomes_valid_refusal(self):
        r=self.answer([TimeoutError('offline fixture')]);self.assertTrue(r['execution_error'])

    def test_retry_records_failed_attempt(self):
        calls=[];p=provider(['invalid',dict(verdict='fail',reason='Incomplete')])
        self.assertEqual(request(p,'Judge',{},Verdict,calls,'fixture').verdict,'fail')
        self.assertEqual(len(calls),2);self.assertIn('contract_error',calls[0])

    def test_partition_covers_every_character_once(self):
        text='Élodie waits;  if it rains, she leaves.'
        units=partition(text,[2,5,2])
        self.assertEqual(''.join(u['text'] for u in units),text)
        for u in units:self.assertEqual(u['text'],text[u['start']:u['end']])
        for cuts in ([0],[999],[True]):
            with self.assertRaises(ValueError):partition(text,cuts)

    def test_real_semantic_verdict_still_required(self):
        r,_=sample();p=provider([dict(split_before=[]),dict(status='not_established',reason='Does not establish claim')])
        j=faithful(r,p);self.assertEqual(j['status'],'ok');self.assertEqual(j['assessed'],1)
        self.assertEqual(j['supported'],0)

    def test_binary_excludes_human_and_duplicate_claim_text(self):
        r,f=sample();f['human']='PRIVATE_VERDICT';r['verification']='PRIVATE_VERDICT'
        data=payload(r,f);self.assertNotIn('PRIVATE_VERDICT',json.dumps(data));self.assertNotIn('claims',data)
        j=evaluate(r,f,provider([dict(verdict='fail',reason='Incomplete')]))
        self.assertEqual(j['status'],'ok');self.assertEqual(j['verdict'],'fail')

    def test_missing_judge_and_malformed_verdict_are_errors(self):
        r,f=sample()
        for outputs in ([TimeoutError('offline fixture')],['invalid','invalid']):
            j=evaluate(r,f,provider(outputs));self.assertEqual(j['status'],'eval_error');self.assertIsNone(j['verdict'])

if __name__=='__main__':unittest.main()
