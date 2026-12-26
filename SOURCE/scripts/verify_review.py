"""Audit the archived evidence without model downloads. Run without python -O."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from statistics import mean
from build_address_review import build
from evaluate_viadminshift import norm, score
from independent_review import cases

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'artifacts/review_2026-12-26'
GOLD = ROOT/'artifacts/research_expansion_2026-10-30'


def read(path):
    with path.open() as f:
        yield from map(json.loads,f)


def verify():
    if not __debug__:
        raise RuntimeError('Use standard Python without -O')
    stats = json.loads((OUT/'retrieval.json').read_text())
    assert sha256((ROOT/'data/rag_dataset_final.jsonl').read_bytes()).hexdigest()==stats['dataset_sha256']
    labels = list(read(GOLD/'research_gold.jsonl'))+list(read(GOLD/'manual_development_gold.jsonl'))
    gold = {(r['split'],r['id']):r for r in labels}
    assert len(gold)==len(labels)==279
    docs = {r['record_id'] for r in read(ROOT/'data/structured_records.jsonl')}
    assert len(docs)==stats['records']==31948
    by_method = defaultdict(dict)
    for r in read(OUT/'rankings.jsonl'):
        k = (r['split'],r['id'])
        method = r['method']
        g = gold[k]
        assert k not in by_method[method] and g['kind']==r['kind']
        top = r['retrieved']
        assert len(top)==len(set(top))<=10 and set(top)<=docs
        positives = set(g['relevant_doc_ids'])
        assert len(positives & docs)==r['known_positives_present']
        assert r['rank']==next((i for i,d in enumerate(top,1) if d in positives),None)
        by_method[method][k] = r
    assert len(by_method)==8 and set(by_method)==set(stats['methods'])
    for m,run in by_method.items():
        assert set(run)=={k for k,g in gold.items() if m!='literal_code_date' or
                          g['kind'] in ('temporal_code','unanswerable_date')}
        test = [r for k,r in run.items() if k[0]=='test']
        pos = [r for r in test if gold['test',r['id']]['relevant_doc_ids']]
        neg = [r for r in test if r not in pos]
        present = [r for r in pos if r['known_positives_present']]
        code = [r for r in pos if r['kind']=='temporal_code']
        other = [r for r in present if r['kind']!='temporal_code']
        assert len(code)==69 and len(neg)==23
        if m!='literal_code_date':
            assert (len(pos),len(present),len(other))==(188,126,57)
            assert Counter(r['kind'] for r in pos if not r['known_positives_present'])=={'merger_clause':30,'destination':32}
        for key,rows in [('test',pos),('available',present),('temporal_code',code),('other_available',other)]:
            if rows:
                mrr = mean(1/r['rank'] if r['rank'] else 0 for r in rows)
                assert isclose(mrr,stats['methods'][m][key]['mrr_at_10'])
        if m in ('literal_code_date','proposed_temporal_province_rrf'):
            assert all(r['rank']==1 for r in code) and all(not r['retrieved'] for r in neg)
    ext = list(read(OUT/'viadminshift.jsonl'))
    questions = {norm(r['question']) for r in ext}
    internal = labels+list(read(ROOT/'SOURCE/evaluation/official_questions.jsonl'))
    assert len(questions)==len(ext)==len({r['id'] for r in ext})==150
    assert questions.isdisjoint(norm(r['question']) for r in internal)
    assert Counter((r['qtype'],r['status']) for r in ext)=={
        ('T6_reverse','answered'):26, ('T6_reverse','abstained'):24,
        ('T4_address','abstained'):50, ('T5_ward_successor','abstained'):50}
    for r in ext:
        metrics = score(dict(r,meta={'new_province_code':r['target_code'],'province_changed':r['province_changed']}),r['status'],r['response'])
        assert all(v==r[k] for k,v in metrics.items())
    assert sum(r['destination_match'] is True for r in ext)==26
    assert Counter(r['province_changed'] for r in ext if r['qtype']=='T6_reverse' and r['status']=='abstained')=={True:15,False:9}
    records = build()
    assert list(read(OUT/'tourism_addresses.jsonl'))==records
    assert Counter(r['status'] for r in records)==dict(direct_source=12,inferred_needs_review=88,
                                                       missing_current=293,unverified_no_legacy_flag=58)
    assert len(cases())==146
    print('Verified:',sum(map(len,by_method.values())),'rankings, 150 external cases, 451 addresses, 146 review items.')


if __name__=='__main__':
    verify()
