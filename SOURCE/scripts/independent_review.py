"""Create shuffled offline packs and compare two independently completed reviews."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import random

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'artifacts/review_2026-12-26'
QA = ROOT/'artifacts/qa_2026-12-22'


def cases():
    items = {}
    for name in ('official_first_run','official_text_only'):
        records = json.loads((QA/(name+'.json')).read_text())['details']
        for r in records:
            ref = 'Cần từ chối vì ngoài phạm vi dữ liệu.' if r['refuse'] else ' · '.join(
                [label+', '.join(r[k]) for label,k in [('Cần có — ','expect'),('Một trong — ','any'),
                ('Cần tránh — ','forbid')] if r[k]])
            items[name+'|'+r['question']] = [r['question'],r['answer'],ref,r['source']]
    for r in map(json.loads,(OUT/'viadminshift.jsonl').read_text().splitlines()):
        if r['status']=='answered':
            items['ViAdminShift|'+r['id']] = [r['question'],r['response'],r['answer']+' (mã '+r['target_code']+')',
                                            'ViAdminShift, '+r['id']+' · Đối chiếu thêm Nghị quyết 202/2025/QH15']
    if len(items)!=146:
        raise ValueError('Unexpected sample size')
    return {hashlib.sha256(k.encode()).hexdigest()[:16]:(k.split('|')[0],v) for k,v in items.items()}


def version(items):
    return hashlib.sha256(json.dumps(items,sort_keys=True).encode()).hexdigest()[:16]


def generate(folder):
    items = cases()
    folder.mkdir(parents=True,exist_ok=True)
    template = (ROOT/'SOURCE/evaluation/review_template.html').read_text()
    for rater in 'AB':
        rows = [[k]+v for k,(_,v) in items.items()]
        random.Random('VieGo-'+rater).shuffle(rows)
        raw = json.dumps(rows,ensure_ascii=False).replace('</','<\\/')
        html = template.replace('RATER_ID',rater).replace('PACK_ID',version(items)).replace('DATA_ROWS',raw)
        (folder/('Phieu_'+rater+'.html')).write_text(html)


def agreement(x,y):
    n = len(x)
    po = sum(a==b for a,b in zip(x,y))/n
    cx,cy = Counter(x),Counter(y)
    pe = sum(cx[k]*cy[k] for k in cx)/n**2
    return {'n':n,'agreement':po,'cohen_kappa':(po-pe)/(1-pe) if pe<1 else None,
            'positive_A':cx[1]/n,'positive_B':cy[1]/n}


def compare(paths):
    items = cases()
    data = {}
    for path in paths:
        obj = json.loads(path.read_text())
        who, scores = obj['rater'],obj['scores']
        if who not in ('A','B') or who in data or obj['pack']!=version(items) or set(scores)!=set(items):
            raise ValueError('Cần đúng hai phiếu A và B đầy đủ, cùng phiên bản.')
        for row in scores.values():
            for key in ['correct','complete']:
                if type(row.get(key)) is not int or row[key] not in (0,1):
                    raise ValueError('Phiếu còn thiếu hoặc có điểm không hợp lệ.')
        data[who] = scores
    result = {}
    for group in sorted(set(v[0] for v in items.values())):
        ids = [k for k,v in items.items() if v[0]==group]
        result[group] = {key:agreement(*[[data[w][k][key] for k in ids] for w in 'AB'])
                         for key in ['correct','complete']}
        result[group]['disagreements'] = [
            dict(question=items[k][1][0],response=items[k][1][1],A=data['A'][k],B=data['B'][k]) for k in ids
            if any(data['A'][k][s]!=data['B'][k][s] for s in ['correct','complete'])]
    return result


if __name__=='__main__':
    p = argparse.ArgumentParser()
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument('--prepare',type=Path)
    choice.add_argument('--compare',type=Path,nargs=2)
    args = p.parse_args()
    if args.prepare:
        generate(args.prepare)
    else:
        print(json.dumps(compare(args.compare),ensure_ascii=False,indent=2))
