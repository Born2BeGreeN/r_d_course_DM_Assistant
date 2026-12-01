"""Offline safety/completeness checks; fixtures are not quality evidence."""
import unittest
from unittest.mock import patch
from hw2.answer_v6 import pack,spans,answer,EVIDENCE_CAP
from evals.hw2.answer.test_safeguards import row
from evals.hw2.scoring_tests.test_scorers import provider
from evals.hw2.scorers import structure


class Packing(unittest.TestCase):
    def test_multiple_chunks_fit_with_logged_stage_budgets(self):
        rows=[row(str(i),('A fact about the gate. '*20)+str(i),start=i*1000,end=i*1000+500) for i in range(5)]
        packed,log=pack('What is at the gate?',rows,{'document_id':'doc'})
        self.assertGreater(len(packed),2)
        self.assertLessEqual(log['evidence_upper_bound'],EVIDENCE_CAP)
        self.assertLessEqual(log['plan_total_bound'],8192);self.assertLessEqual(log['selection_total_bound'],8192)

    def test_containment_replacement_preserves_source_span(self):
        a=row('small','The gate is locked.',start=10,end=29)
        b=row('large','Heading\n\nThe gate is locked. Keep away.',start=0,end=40)
        packed,log=pack('Gate?',[a,b],{})
        self.assertEqual([r['chunk_id'] for r in packed],['large'])
        self.assertEqual(log['aliases'],[dict(chunk_id='small',represented_by='large')])

    def test_scope_cannot_widen(self):
        with self.assertRaises(ValueError):pack('Gate?',[row()],{'document_id':'sibling'})

    def test_pdf_wrapping_and_unpunctuated_table_rows_are_citable(self):
        text='The gate is\nlocked.\n\nThread | Sound\nAmber | rain on glass'
        catalog=spans([dict(chunk_id='x',text=text)])
        quotes=[s['text'] for s in catalog]
        self.assertIn('The gate is\nlocked.',quotes);self.assertIn('Amber | rain on glass',quotes)
        for s in catalog:self.assertEqual(text[s['start']:s['end']],s['text'])

    def test_partial_question_answer_can_be_combined_without_new_prose(self):
        rows=[row('chunk_a','The gate is locked. Nell holds the key.')]
        p=provider([dict(parts=['Is the gate locked?','Who holds the key?']),
            dict(reason='Gate fact',span_ids=['s1']),dict(reason='Key fact',span_ids=['s2']),
            dict(reason='One required fact',supported=True,relevant=True,atomic=True,names_preserved=True),
            dict(reason='Other required fact',supported=True,relevant=True,atomic=True,names_preserved=True)])
        result=answer('Is the gate locked, and who holds the key?',rows,{},p)
        self.assertEqual(len(result['claims']),2);self.assertTrue(structure(result)['valid'])
        self.assertEqual(result['claims'][1]['text'],'Nell holds the key.')

    def test_semantic_rejection_is_not_overridden_by_partial_coverage(self):
        p=provider([dict(parts=['Who holds the key?']),dict(reason='Related name',span_ids=['s1']),
            dict(reason='Wrong entity',supported=False,relevant=True,atomic=True,names_preserved=True)])
        result=answer('Who holds the key?',[row(text='The gate is locked.')],{},p)
        self.assertEqual(result['claims'],[]);self.assertNotIn('execution_error',result)

    def test_unknown_ids_fail_closed(self):
        p=provider([dict(parts=['Gate?']),dict(reason='Bad',span_ids=['invented']),dict(reason='Bad',span_ids=['invented'])])
        result=answer('Gate?',[row()],{},p);self.assertTrue(result['execution_error'])

    def test_budget_overflow_is_visible(self):
        with self.assertRaisesRegex(ValueError,'budget'):pack('Q'*9000,[row()],{})

    def test_v7_uses_original_question_without_generated_parts(self):
        from hw2.answer_v7 import answer as current
        p=provider([dict(reason='Both requested facts',span_ids=['s1','s2']),
            dict(reason='Gate fact',supported=True,relevant=True,atomic=True,names_preserved=True),
            dict(reason='Key fact',supported=True,relevant=True,atomic=True,names_preserved=True)])
        question='Is the gate locked and who has the key?'
        result=current(question,[row('chunk_a','The gate is locked. Nell has the key.')],{},p)
        self.assertEqual(len(result['claims']),2);self.assertTrue(structure(result)['valid'])
        self.assertNotIn('question_parts',result)
        for c in result['calls']:self.assertEqual(c['input']['question'],question)

    def test_v7_all_six_allowed_claims_still_require_semantics(self):
        from hw2.answer_v7 import answer as current
        text=' '.join(f'Gate {i} is locked.' for i in range(6))
        outputs=[dict(reason='Six gates',span_ids=[f's{i+1}' for i in range(6)])]
        outputs += [dict(reason='Wrong relation',supported=False,relevant=True,atomic=True,names_preserved=True)]*6
        result=current('Which gates are locked?',[row('chunk_a',text)],{},provider(outputs))
        self.assertEqual(result['claims'],[]);self.assertEqual(len(result['rejected_claims']),6)

    def test_v7_overflow_skips_are_explicit(self):
        from hw2.answer_v7 import pack as current
        rows=[row(str(i),('A factual sentence. '*60)+str(i),start=i*2000,end=i*2000+1500) for i in range(5)]
        packed,log=current('Which fact?',rows,{})
        self.assertTrue(log['skips']);self.assertLessEqual(log['selection_total_bound'],8192)
        self.assertEqual(log['included_ids'],[r['chunk_id'] for r in packed])

    def test_v8_shape_guard_preserves_rows_and_rejects_headings(self):
        from hw2.answer_v8 import assertive_shape
        self.assertFalse(assertive_shape('COMPELLED BY THE GAME','COMPELLED BY THE GAME'))
        self.assertFalse(assertive_shape('and remain','and remain'))
        self.assertTrue(assertive_shape('• A beetle on wedge III','• A beetle on wedge III'))
        table='Thread | Sound\nAmber | rain on glass'
        self.assertFalse(assertive_shape('Thread | Sound',table))
        self.assertTrue(assertive_shape('Amber | rain on glass',table))

    def test_v8_guard_does_not_hide_execution_errors_or_create_claims(self):
        from hw2.answer_v8 import enforce
        from evals.hw2.scoring_tests.test_scorers import sample
        original,_=sample();original['execution_error']=True
        result=enforce(original);self.assertTrue(result['execution_error'])
        self.assertEqual(result['claims'],original['claims'])
        original.pop('execution_error');original['claims'][0]['text']='Heading'
        result=enforce(original);self.assertEqual(result['claims'],[])
        self.assertEqual(result['reason'],'no_assertive_claims')
        self.assertEqual(original['claims'][0]['text'],'Heading')

if __name__=='__main__':unittest.main()
