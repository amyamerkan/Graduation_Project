"""Recompute the scores, sample separation and before/after counts without inference."""
from collections import Counter
from pathlib import Path
import argparse
import json

from evaluate_address_conversion import ROOT, OUT, read, norm, score, summarize, split_samples
from verify_official_questions import judge


def verify(folder, items=None):
    if not __debug__:
        raise RuntimeError('Run Python without -O')
    baseline = read(OUT/'viadminshift.jsonl')
    previous = {r['id']:r for r in baseline}
    assert len(previous)==len(baseline)==150
    seen, questions = set(), set()
    fixed = retained = 0
    stats = {}
    gold = split_samples(items.read_bytes()) if items else (None,)*3
    for (name, size), source in zip([('replay',150),('additional',213),('heldout',200)],gold):
        rows = read(folder/(name+'.jsonl'))
        assert len(rows)==size
        for i,r in enumerate(rows):
            key = ('province' if r['qtype']=='T6_reverse' else 'ward',r['old_code'])
            assert key not in seen and norm(r['question']) not in questions
            seen.add(key)
            questions.add(norm(r['question']))
            if source:
                assert all(source[i][k]==r[k] for k in ('question','answer','qtype','id'))
                assert source[i]['meta']['old_'+key[0]+'_code']==r['old_code']
                assert source[i]['meta']['new_'+key[0]+'_code']==r['expected_code']
            match = score(r,r['response'],r['status'])
            assert match==r['destination_match']
            if r['status']=='answered':
                assert r['check']=='supported' and r['source_ids']
            if name=='replay':
                old = previous[r['id']]
                assert old['question']==r['question'] and old['answer']==r['answer']
                fixed += int(old['status']=='abstained' and match)
                retained += int(old['status']=='answered' and match)
        stats[name] = summarize(rows)
    cases = read(ROOT/'SOURCE/evaluation/official_questions.jsonl')
    internal = read(folder/'internal.jsonl')
    assert len(internal)==len(cases)==60
    for case,result in zip(cases,internal):
        assert all(result[k]==v for k,v in case.items())
        assert judge(case,result)==result['outcome']
    stats['internal'] = dict(Counter(r['outcome'] for r in internal))
    assert stats==json.loads((folder/'summary.json').read_text())
    print('Previously abstained, now matching:', fixed, '/ 124')
    print('Previously answered, still matching:',retained, '/ 26')
    for group in ('replay','additional','heldout'):
        print(group,stats[group]['all'])
    print('Internal:',stats['internal'])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--folder',type=Path,default=ROOT/'artifacts/address_conversion_2026-12-26')
    parser.add_argument('--items',type=Path,help='Optional original pinned ViAdminShift file')
    args = parser.parse_args()
    verify(args.folder,args.items)
