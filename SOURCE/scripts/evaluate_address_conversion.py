"""Replay the original sample and evaluate a distinct set of source localities."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

from evaluate_viadminshift import ROOT, OUT, URL, norm, sample

DESTINATION = re.compile(r" (?:thuộc|thành|là) ((?:Tỉnh|Thành phố|Phường|Xã|Đặc khu) [^()]+?) \(mã (\d{2}|\d{5})\)\.", re.IGNORECASE)


def read(path):
    return list(map(json.loads,path.read_text().splitlines()))


def split_samples(raw):
    original = sample(raw)  # also verifies the pinned input digest
    before = read(OUT/'viadminshift.jsonl')
    assert len(original)==len(before)==150
    assert all(all(a[k]==b[k] for k in ('id','question','answer')) for a,b in zip(original,before))
    all_items = list(map(json.loads,raw.splitlines()))
    known = {norm(x['question']) for x in original}
    for p in ['SOURCE/evaluation/official_questions.jsonl','artifacts/research_expansion_2026-10-30/research_gold.jsonl',
              'artifacts/research_expansion_2026-10-30/manual_development_gold.jsonl']:
        known.update(norm(r['question']) for r in read(ROOT/p))
    def key(r):
        return ('province', r['meta']['old_province_code']) if r['qtype']=='T6_reverse' else ('ward',r['meta']['old_ward_code'])
    used = set(map(key,original))
    other = []
    heldout = []
    groups = [('T5_ward_successor','__reform',100), ('T4_address','accented',50),('T4_address','-nd',50)]
    for kind,variant,n in [('T6_reverse','__reform',13)] + groups + groups:
        pool = [r for r in all_items if r['qtype']==kind and r['format']=='short' and
                (not r['id'].endswith('-nd') if variant=='accented' else r['id'].endswith(variant))]
        count = 0
        for r in sorted(pool,key=lambda x:hashlib.sha256(('VieGoLocalities|'+x['id']).encode()).digest()):
            if key(r) in used or norm(r['question']) in known:
                continue
            (other if len(other)<213 else heldout).append(r)
            used.add(key(r))
            known.add(norm(r['question']))
            count += 1
            if count==n:
                break
        if count!=n:
            raise ValueError((kind,variant,count))
    return original,other,heldout


def score(row, response, status):
    # Score the explicit destination, never a source name echoed in the question.
    targets = DESTINATION.findall(response)
    if status not in ('answered','partial') or len(targets)!=1:
        return False
    name,code = targets[0]
    if row['qtype']=='T5_ward_successor':
        name = name.split(',')[0]
    return norm(name)==norm(row['answer']) and code==row['expected_code']


def evaluate(rows,ask):
    for x in rows:
        result = ask(x['question'])
        response = result['answer'].split('Nguồn minh chứng')[0].strip()
        province = x['qtype']=='T6_reverse'
        level = 'province' if province else 'ward'
        item = {k:x[k] for k in ('id','qtype','question','answer')}
        item.update(old_code=x['meta'][f'old_{level}_code'],expected_code=x['meta'][f'new_{level}_code'],
                    response=response,status=result['status'],check=result['cross_check']['status'],
                    source_ids=sorted({s for c in result['citations'] for s in c.get('source_record_ids',[])}))
        item['destination_match'] = score(item,response,result['status'])
        yield item


def summarize(rows):
    groups = {}
    for kind in ('T6_reverse','T5_ward_successor','T4_address','all'):
        part = [r for r in rows if kind=='all' or r['qtype']==kind]
        groups[kind] = dict(n=len(part),status=dict(Counter(x['status'] for x in part)),
                            matched=sum(x['destination_match'] for x in part),
                            name_code_only=sum('trùng tên và mã' in x['response'] for x in part))
    return groups


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--items',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    replay,other,heldout = split_samples(args.items.read_bytes() if args.items else urlopen(URL,timeout=90).read())
    from vn_assistant.api import chat,ChatRequest,get_answer_service
    service = get_answer_service()
    def ask(question):
        return chat(ChatRequest(question=question,history=[]),service=service)
    args.output.mkdir(exist_ok=False,parents=True)
    summary = {}
    for label,rows in [('replay',replay),('additional',other),('heldout',heldout)]:
        results = []
        with (args.output/(label+'.jsonl')).open('x') as f:
            for result in evaluate(rows,ask):
                results.append(result)
                print(json.dumps(result,ensure_ascii=False),file=f,flush=True)
        summary[label] = summarize(results)
        print(label,summary[label],flush=True)
    from verify_official_questions import judge
    internal = []
    for case in read(ROOT/'SOURCE/evaluation/official_questions.jsonl'):
        result = ask(case['question'])
        internal.append(dict(case,outcome=judge(case,result),status=result['status'],
                             answer=result['answer'].split('Nguồn minh chứng')[0].strip()))
    summary['internal'] = dict(Counter(x['outcome'] for x in internal))
    (args.output/'internal.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in internal))
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')


if __name__=='__main__':
    main()
