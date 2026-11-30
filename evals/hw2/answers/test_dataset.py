"""Offline candidate, review-gate and label-isolation tests; no model calls."""
import copy
import unittest
from unittest.mock import Mock
from hw2.answer_runtime import RuntimeQuestion, invoke
from hw2.answer_set import DIRECTORY, lines, validate, freeze, label_hash

class HeldOutChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.rows=lines(DIRECTORY/'candidates.jsonl')

    def test_balance_and_reviews(self):
        report=validate(self.rows)
        self.assertEqual(report['categories'],dict(ordinary=12,trap=4,no_answer=4))
        self.assertEqual(report['pending_review_ids'],[])
        approved=[r for r in self.rows if r['review']['status']=='approved']
        self.assertEqual(len(approved),20)
        self.assertTrue(all(r['review']['reviewed_on']==('2026-11-30' if r['question_id']=='ans16' else '2026-11-28') for r in approved))
        self.assertEqual(report['staged_questions'],[])
        self.assertEqual(report['resolved_frozen_questions'],20)

    def test_generator_receives_only_user_input(self):
        for row in self.rows:
            poisoned=copy.deepcopy(row)
            poisoned['expected_answer']='SECRET_GOLD_DO_NOT_SEND'
            poisoned['review']['reviewer']='SECRET_MANUAL_LABEL'
            spy=Mock(return_value='offline-only')
            request=RuntimeQuestion.from_dict(poisoned['runtime'])
            invoke(request,spy)
            spy.assert_called_once_with(row['runtime']['question'],row['runtime']['scope'])
            self.assertNotIn('SECRET_',repr(spy.call_args))

    def test_full_gold_record_forbidden(self):
        with self.assertRaises(ValueError): RuntimeQuestion.from_dict(self.rows[0])
        with self.assertRaises(TypeError): invoke(self.rows[0],Mock())
        with self.assertRaises(ValueError): RuntimeQuestion.from_dict(dict(question='q',scope={},expected_answer='secret'))
        with self.assertRaises(ValueError): RuntimeQuestion.from_dict(dict(question='q',scope={'expected_answer':'secret'}))

    def test_duplicate_rejected(self):
        rows=copy.deepcopy(self.rows);rows[1]['runtime']=rows[0]['runtime']
        with self.assertRaisesRegex(ValueError,'Duplicate'): validate(rows)

    def test_forged_span_rejected(self):
        rows=copy.deepcopy(self.rows);rows[0]['essential_facts'][0]['evidence'][0]['supporting_span']='invented'
        with self.assertRaises(ValueError): validate(rows)

    def test_gold_scope_injection_rejected(self):
        rows=copy.deepcopy(self.rows);rows[2]['runtime']['scope']={'document_id':'trilemma_56'}
        with self.assertRaises(ValueError): validate(rows)

    def test_no_answer_needs_search(self):
        rows=copy.deepcopy(self.rows);rows[19]['absence_search']=None
        with self.assertRaises(ValueError): validate(rows)

    def test_approval_requires_exact_labels(self):
        rows=copy.deepcopy(self.rows)
        rows[0]['review']=dict(status='approved',reviewer='fixture only',reviewed_on='2026-11-26',record_sha256='wrong')
        with self.assertRaisesRegex(ValueError,'Stale'): validate(rows)
        self.assertEqual(label_hash(self.rows[0]),label_hash(dict(self.rows[0],review={})))

    def test_freeze_fails_before_writing(self):
        rows=copy.deepcopy(self.rows)
        rows[15]['review']['status']='pending'
        report=validate(rows)
        before={name:(DIRECTORY/name).read_bytes() if (DIRECTORY/name).exists() else None for name in ('freeze.json','runtime.jsonl')}
        with self.assertRaisesRegex(ValueError,'Freeze blocked'): freeze(rows,report)
        after={name:(DIRECTORY/name).read_bytes() if (DIRECTORY/name).exists() else None for name in before}
        self.assertEqual(before,after)

if __name__=='__main__': unittest.main()
