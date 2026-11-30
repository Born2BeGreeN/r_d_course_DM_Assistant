"""Offline and real index checks for explicit version isolation; no answer calls."""
import json
from pathlib import Path
from hw2.retrieval import ROOT,DATA,Search,scope,encoded,digest,fingerprint,corpus
from hw2.answer_set import validate


def main():
    rows=corpus();lantern=[r for r in rows if r['document_id']=='dm_lantern_quay_signal']
    assert {r['version'] for r in lantern}=={'1.0','2.0'}
    assert {r['version'] for r in scope(lantern,{})}=={'2.0'}
    assert {r['version'] for r in scope(lantern,{'version':'1.0'})}=={'1.0'}
    assert scope(lantern,{'version':'99.0'})==[]
    broken=[dict(r,revision_status=None) for r in lantern]
    try: scope(broken,{})
    except ValueError: pass
    else: raise AssertionError('Ambiguous editions widened')
    contradictory=lantern+[dict(lantern[0],raw_sha256='conflicting bytes')]
    try: scope(contradictory,{'version':'1.0'})
    except ValueError: pass
    else: raise AssertionError('Conflicting bytes accepted')
    search=Search();reports=[]
    try:
        for mode in ('dense_only','hybrid','hybrid_rerank'):
            for version in ('1.0','2.0',None,'99.0'):
                filters={'document_id':'dm_lantern_quay_signal'}
                if version is not None: filters['version']=version
                report=search.query('Lantern Quay night signal',filters,mode,5,20)
                ids={k for k,_ in report['dense_candidates']}|{k for k,_ in report['bm25_candidates']}|set(report['hybrid_pool_ids'])
                eligible={r['chunk_id'] for r in scope(lantern,filters)}
                assert ids<=eligible
                assert all(r['chunk_id'] in eligible for r in report['results'])
                if version=='99.0': assert not report['results'] and not ids
                else:
                    assert report['results']
                    assert {r['version'] for r in report['results']}=={version or '2.0'}
                    expected='two blue lamps' if version=='1.0' else 'one amber lamp'
                    assert any(expected in r['text'] for r in report['results'])
                reports.append(report)
        group=search.query('Lantern Quay night signal',{'adventure_group':'dm_lantern_quay'},'hybrid',5,20)
        assert group['results'] and all(r['version']=='2.0' for r in group['results'])
        reports.append(group)
        first=search.query('Lantern Quay night signal',{'document_id':'dm_lantern_quay_signal','version':'2.0'},'hybrid',5,20)
        second=search.query('Lantern Quay night signal',{'document_id':'dm_lantern_quay_signal','version':'2.0'},'hybrid',5,20)
        assert encoded(first)==encoded(second)
    finally: search.close()
    state=validate();assert state['pending_review_ids']==['ans16'] and not state['blockers'] and not state['staged_questions']
    strategy=json.loads((ROOT/'results/hw2/corpus_v2_20261129/selected_strategy.json').read_bytes())
    assert strategy['index_id']==fingerprint()[0]
    output=ROOT/'results/hw2/corpus_v2_20261129/version_checks.json'
    with output.open('xb') as f:f.write(encoded(dict(index_id=strategy['index_id'],queries=reports,query_count=len(reports),stable_repeat=True,
        scope_conflicts_rejected=True,answer_generation_calls=0,pending_review_ids=state['pending_review_ids']))+b'\n')
    print('Verified 13 real retrieval scopes + stable repeat; old/current isolated; only ans16 review remains.')

if __name__=='__main__': main()
