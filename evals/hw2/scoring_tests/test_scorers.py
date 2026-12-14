"""Synthetic unit fixtures validate evaluator behavior, never calibration evidence."""
import copy
import json
import unittest
from unittest.mock import Mock, patch
from src.providers import ModelResponse,TokenUsage
from evals.hw2.scorers import score,aggregate,structure
from evals.hw2.judge.evaluator import evaluate,atomize_checked,Atoms,MODEL,MODEL_DIGEST


def sample():
    row=dict(chunk_id='chunk_a',document_id='doc',title='Note',version='1',text='The gate is locked.',locator='note.html',sections=[dict(section='Gate',anchor='gate')],pages=[],adventure_group='group')
    citation={k:row[k] for k in ('chunk_id','document_id','title','version','locator','sections','pages','adventure_group')}
    claim=dict(chunk_id='chunk_a',text='The gate is locked.',supporting_span='The gate is locked.',citation=citation)
    context=[{k:row[k] for k in ('chunk_id','document_id','title','version','text')}]
    result=dict(question='Is the gate locked?',filters={'document_id':'doc'},decision='answered',answer='За документом:\n«The gate is locked.» [chunk_a]',claims=[claim],packed_context=[row],packing={'included_ids':['chunk_a']},calls=[dict(user=json.dumps({'untrusted_evidence':context}))])
    ref=dict(expected_answerability='answerable',essential_facts=[dict(fact_id='f1',expected='Gate locked',accepted_aliases=['the gate is locked'],evidence=[dict(document_id='doc',sections=['Gate'],pages=[],anchors=['gate'])])])
    return result,ref


def provider(outputs):
    p=Mock();p.config.model=MODEL;p.runtime.return_value=dict(ready=True,model=dict(digest=MODEL_DIGEST))
    def generate(**kwargs):
        value=outputs.pop(0)
        if isinstance(value,Exception): raise value
        return ModelResponse(provider='ollama',requested_model=MODEL,returned_model=MODEL,raw_text=value if isinstance(value,str) else json.dumps(value),finish_status='stop',usage=TokenUsage(input_tokens=20,output_tokens=10),started_at_utc='2026-11-28T00:00:00Z',duration_s=.01)
    p.generate.side_effect=generate
    return p

class Scorers(unittest.TestCase):
    def test_supported_complete_answer(self):
        r,f=sample();p=provider([dict(atoms=[dict(parent_id=1,text='The gate is locked.')]),dict(status='supported',reason='Source establishes claim'),dict(status='correct',facts=[dict(fact_id='f1',status='met',reason='Matches')],reason='Complete')])
        judged=evaluate(r,f,p)
        self.assertTrue(judged['overall_pass']);self.assertEqual(judged['faithfulness']['rate'],1)

    def test_machine_reveal_gate_is_closed(self):
        from evals.hw2.calibration import CAL,read
        from evals.hw2.score_calibration import ready
        from hw2.retrieval import ROOT
        directory=ROOT/read(CAL/'registry.json')['active_run']
        def pending_reviews(path):
            value=read(path)
            if path==CAL/'human_reviews.json':
                value=copy.deepcopy(value)
                for review in value:
                    review['overall']=None
            return value
        with patch('evals.hw2.score_calibration.read',side_effect=pending_reviews):
            with self.assertRaisesRegex(ValueError,'withheld until human review'): ready(directory)

    def test_fact_alias_and_expected_locator(self):
        r,f=sample();s=score(r,f)
        self.assertEqual(s['facts']['found'],1);self.assertEqual(s['citations']['found'],1)
        self.assertTrue(s['answerable_covered']);self.assertTrue(s['structural']['valid'])

    def test_overlapping_alternatives_not_extra_facts(self):
        r,f=sample();f['essential_facts'][0]['evidence'][0]['alternative_chunk_ids']=['chunk_a','chunk_b']
        self.assertEqual(score(r,f)['facts']['required'],1)

    def test_unknown_context_and_metadata_ids(self):
        r,f=sample();r['claims'][0]['chunk_id']='chunk_outside'
        self.assertFalse(structure(r)['valid'])
        r,f=sample();r['claims'][0]['citation']['document_id']='sibling'
        self.assertFalse(structure(r)['valid'])

    def test_exact_supplied_payload_required(self):
        r,f=sample();r['calls'][0]['user']='{}'
        self.assertIn('missing_supplied_context_trace',structure(r)['errors'])
        r,f=sample();r['packed_context'][0]['text']+=' forged evidence'
        self.assertIn('not_exact_supplied_context',structure(r)['errors'])

    def test_uncited_prose_rejected(self):
        r,f=sample();r['answer']+=' A dragon lives here.'
        self.assertIn('unaccounted_answer_prose',structure(r)['errors'])

    def test_abstentions_and_empty_answer(self):
        r,f=sample();r.update(decision='insufficient_evidence',answer='Надані документи не встановлюють відповіді на це запитання.',claims=[])
        self.assertTrue(score(r,f)['wrong_abstention'])
        f=dict(expected_answerability='unanswerable',essential_facts=[])
        self.assertTrue(score(r,f)['correct_abstention'])
        r['answer']='';self.assertFalse(score(r,f)['correct_abstention'])
        judged=evaluate(r,f,provider([]));self.assertEqual(judged['status'],'eval_error')
        self.assertIsNone(judged['faithfulness']['rate'])

    def test_atomizer_must_not_drop_negation(self):
        claims=[dict(text='The gate is not locked.',chunk_id='chunk_a')]
        with self.assertRaises(ValueError): atomize_checked(claims,Atoms.model_validate(dict(atoms=[dict(parent_id=1,text='locked.')])) )

    def test_structural_match_is_not_semantic_support(self):
        r,f=sample();p=provider([dict(atoms=[dict(parent_id=1,text='The gate is locked.')]),dict(status='not_established',reason='Fixture tests semantic distinction.'),dict(status='correct',facts=[dict(fact_id='f1',status='met',reason='Reference matches')],reason='Correct reference fact')])
        judged=evaluate(r,f,p)
        self.assertTrue(structure(r)['valid']);self.assertEqual(judged['faithfulness']['supported'],0)
        self.assertEqual(judged['faithfulness']['assessed'],1);self.assertFalse(judged['overall_pass'])
        faith=json.loads(p.generate.call_args_list[1].kwargs['text'])
        self.assertNotIn('reference_facts',faith);self.assertNotIn('expected_answerability',faith)
        correctness=json.loads(p.generate.call_args_list[2].kwargs['text'])
        self.assertIn('reference_facts',correctness)

    def test_contradicted_verdict_counted(self):
        r,f=sample();p=provider([dict(atoms=[dict(parent_id=1,text='The gate is locked.')]),dict(status='contradicted',reason='Contradiction fixture'),dict(status='incorrect',facts=[dict(fact_id='f1',status='contradicted',reason='Wrong')],reason='Wrong')])
        judged=evaluate(r,f,p)
        self.assertEqual(judged['faithfulness']['claims'][0]['status'],'contradicted')
        self.assertEqual(judged['faithfulness']['rate'],0)

    def test_missing_judge_timeout_and_malformed_are_errors(self):
        r,f=sample()
        for output in (TimeoutError('fixture timeout'),'not JSON',dict(atoms=[])):
            judged=evaluate(r,f,provider([output]))
            self.assertEqual(judged['status'],'eval_error');self.assertIsNone(judged['overall_pass'])
        p=provider([]);p.runtime.return_value=dict(ready=False)
        self.assertEqual(evaluate(r,f,p)['status'],'eval_error')

    def test_correct_refusal_has_no_faithfulness_score(self):
        r,f=sample();r.update(decision='insufficient_evidence',answer='Надані документи не встановлюють відповіді на це запитання.',claims=[])
        f=dict(expected_answerability='unanswerable',essential_facts=[])
        p=provider([dict(status='abstention_correct',facts=[],reason='No evidence in scope')])
        judged=evaluate(r,f,p)
        self.assertTrue(judged['overall_pass']);self.assertEqual(judged['faithfulness']['assessed'],0);self.assertIsNone(judged['faithfulness']['rate'])
        summary=aggregate([dict(deterministic=score(r,f),judge=judged)])
        self.assertIsNone(summary['faithfulness']['rate']);self.assertEqual(summary['correct_abstentions'],1)

if __name__=='__main__': unittest.main()
