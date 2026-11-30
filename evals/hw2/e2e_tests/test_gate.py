"""Offline gate tests. Fixtures are not real quality measurements."""
import copy
import json
from pathlib import Path
import tempfile
import contextlib
import io
import unittest
from unittest.mock import patch,Mock
from evals.hw2.e2e import grade,metrics,retrieval_score,main,POLICY
from evals.hw2.calibration import read
from evals.hw2.calibrate_v2 import comparison
from evals.hw2.judge.binary_v2 import payload,evaluate
from evals.hw2.scoring_tests.test_scorers import sample

class Gate(unittest.TestCase):
    def setUp(self):
        self.policy=read(POLICY)
        self.good={k:1 for k in self.policy['minimum']}
        self.good.update({k:0 for k in self.policy['maximum']})
        self.good.update(questions=20,answerable=15,unanswerable=5,generated_records=20,scored_records=20,calibration_reviewed_answers=14)

    def test_complete_quality_pass(self): self.assertEqual(grade(self.good,self.policy)['exit_code'],0)

    def test_always_abstain_cannot_pass(self):
        m=dict(self.good,binary_answer_quality=.25,essential_fact_match=0,answerable_coverage=0,expected_citation_coverage=0,faithfulness=None,citation_validity=None,wrong_abstention_rate=1)
        g=grade(m,self.policy);self.assertFalse(g['passed']);self.assertEqual(g['exit_code'],1)

    def test_incomplete_cannot_pass(self):
        for field in ('generated_records','scored_records','questions'):
            m=dict(self.good);m[field]=19
            self.assertEqual(grade(m,self.policy)['exit_code'],2)

    def test_errors_never_pass(self):
        for field in ('answer_execution_errors','judge_eval_errors','calibration_eval_errors'):
            m=dict(self.good);m[field]=1
            self.assertEqual(grade(m,self.policy)['exit_code'],2)

    def test_null_faithfulness_not_perfect(self):
        m=dict(self.good,faithfulness=None)
        self.assertFalse(grade(m,self.policy)['passed'])

    def test_calibration_agreement_uses_all_N(self):
        items=[dict(case_id='a',human='pass',judge=dict(status='ok',verdict='pass',reason='yes')),dict(case_id='b',human='fail',judge=dict(status='eval_error'))]
        c=comparison(items);self.assertEqual(c['agreement'],.5);self.assertEqual(c['N'],2)
        self.assertEqual(c['confusion_rows_human_columns_judge']['pass']['pass'],1)
        self.assertEqual(c['eval_error_ids'],['b'])

    def test_binary_prompt_projection_excludes_human(self):
        r,f=sample();r['human']='SECRET_MANUAL_LABEL';f['human']='SECRET_MANUAL_LABEL';f['review']={'notes':'SECRET_MANUAL_LABEL'}
        text=json.dumps(payload(r,f));self.assertNotIn('SECRET_MANUAL_LABEL',text);self.assertNotIn('review',payload(r,f))

    def test_retrieval_counts_alternatives_once_and_checks_scope(self):
        r,f=sample();f['essential_facts'][0]['evidence'][0]['alternative_chunk_ids']=['chunk_a','chunk_b']
        r['retrieval']=dict(results=[dict(chunk_id='chunk_a',document_id='doc'),dict(chunk_id='chunk_b',document_id='doc')])
        self.assertEqual(retrieval_score(r,f)['found'],1);self.assertEqual(retrieval_score(r,f)['required'],1)
        r['retrieval']['results'][0]['document_id']='other'
        with self.assertRaises(ValueError): retrieval_score(r,f)

    def test_binary_missing_judge_is_error(self):
        r,f=sample();p=Mock();p.runtime.return_value={'ready':False}
        j=evaluate(r,f,p);self.assertEqual(j['status'],'eval_error');self.assertIsNone(j['verdict'])

    def test_blocked_preflight_never_generates(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('evals.hw2.e2e.ROOT',Path(tmp)),patch('evals.hw2.e2e.preflight',return_value=([],self.policy,{},None,{},['Missing human review: ans16'])),patch('evals.hw2.e2e.invoke') as generate,patch('sys.argv',['e2e']):
                self.assertEqual(main(),2);generate.assert_not_called()
                artifact=next(Path(tmp).rglob('report.json'))
                report=json.loads(artifact.read_bytes());self.assertIsNone(report['metrics']);self.assertEqual(report['generated_answers'],0)

    def test_full_pipeline_mocked_20_counts_and_label_boundary(self):
        # Entirely synthetic integration; never written to real result directories.
        rows=[]
        for i in range(20):
            _,ref=sample()
            if i>=15: ref=dict(expected_answerability='unanswerable',essential_facts=[])
            rows.append(dict(ref,question_id=f'fixture{i}',runtime=dict(question=f'fixture question {i}',scope={'document_id':'doc'})))
        calibration={'comparison':{'N':14,'agreement':.9,'eval_error_ids':[]}}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=root/'dataset';data.mkdir()
            (data/'candidates.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
            (data/'runtime.jsonl').write_text(''.join(json.dumps(dict(question_id=r['question_id'],runtime=r['runtime']))+'\n' for r in rows),encoding='utf-8')
            seen=[]
            def generate(request):
                self.assertEqual(set(vars(request)),{'question','scope'})
                i=len(seen);seen.append(request);r,_=sample();r['question']=request.question
                r['retrieval']={'results':[dict(chunk_id='chunk_a',document_id='doc')]}
                if i>=15: r.update(decision='insufficient_evidence',answer='Надані документи не встановлюють відповіді на це запитання.',claims=[],reason='model_abstained')
                p=root/f'fixture_answer{i}.json';p.write_text(json.dumps(r),encoding='utf-8');return r,p
            for row in rows:
                for fact in row['essential_facts']: fact['evidence'][0]['alternative_chunk_ids']=['chunk_a']
            def faithful(r): return dict(status='ok',supported=int(bool(r['claims'])),assessed=int(bool(r['claims'])),calls=[])
            with patch('evals.hw2.e2e.ROOT',root),patch('evals.hw2.e2e.DIRECTORY',data),patch('evals.hw2.e2e.preflight',return_value=(rows,self.policy,{},None,calibration,[])),patch('evals.hw2.e2e.invoke',side_effect=generate),patch('evals.hw2.e2e.binary_evaluate',return_value=dict(status='ok',verdict='pass',calls=[])),patch('evals.hw2.e2e.faithfulness',side_effect=faithful),patch('sys.argv',['e2e']),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(),0)
            self.assertEqual(len(seen),20)
            report=json.loads(next(root.rglob('report.json')).read_bytes())
            self.assertEqual(report['metrics']['scored_records'],20)
            self.assertEqual(report['metrics']['correct_abstention_rate'],1)

if __name__=='__main__': unittest.main()
