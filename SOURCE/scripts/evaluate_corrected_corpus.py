"""Re-evaluate the frozen labels on the deployed corpus, plus a literal lookup control."""
from collections import defaultdict, Counter
from pathlib import Path
import hashlib
import json
import re
from run_research_experiments import (evaluate, metrics, EmbeddingConfig, create_encoder,
                                     QuestionRouter, iter_records, faiss)

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'artifacts/review_2026-12-26'
GOLD = ROOT/'artifacts/research_expansion_2026-10-30'


def literal_index(records):
    index = defaultdict(list)
    for r in records:
        if r['record_type'] == 'administrative_snapshot':
            d = r['data']
            index[(d['code'], d['snapshot_date'])].append(r['record_id'])
    return index


def lookup(question, index):
    codes = re.findall(r'(?<!\d)\d{5}(?!\d)', question)
    dates = re.findall(r'\b\d{4}-\d{2}-\d{2}\b', question)
    if len(codes) != 1 or len(dates) != 1:
        return []
    return sorted(index.get((codes[0], dates[0]), []))[:10]


def summarize(rows):
    test = [r for r in rows if r['split']=='test']
    available = [r for r in test if r['known_positives_present']]
    groups = {'test': test, 'available': available,
              'other_available': [r for r in available if r['kind']!='temporal_code'],
              'dev': [r for r in rows if r['split']=='dev'],
              'manual_dev': [r for r in rows if r['split']=='manual_dev']}
    for kind in sorted({r['kind'] for r in test}):
        groups[kind] = [r for r in test if r['kind']==kind]
    return {k:{a:b for a,b in metrics(v).items() if a!='ranking_p50_ms'}
            for k,v in groups.items() if v}


def main():
    faiss.omp_set_num_threads(2)
    digest = hashlib.sha256((ROOT/'data/rag_dataset_final.jsonl').read_bytes()).hexdigest()
    cfg = json.loads((ROOT/'artifacts/faiss/index_config.json').read_text())
    if digest != cfg['build_signature']['dataset_sha256']:
        raise ValueError('Rebuild the index for this dataset')
    records = list(iter_records(ROOT/'data/structured_records.jsonl'))
    gold = list(iter_records(GOLD/'research_gold.jsonl')) + list(iter_records(GOLD/'manual_development_gold.jsonl'))
    print(Counter((r['split'],r['kind']) for r in gold),flush=True)
    encoder = create_encoder(EmbeddingConfig(device='cpu'))
    vectors = encoder.encode_queries([r['question'] for r in gold])
    router = QuestionRouter(ROOT/'artifacts/router/router.joblib')
    runs,_,_ = evaluate(ROOT,records,gold,vectors,router=router)
    index = literal_index(records)
    control = []
    for r in gold:
        found = lookup(r['question'],index)
        if r['kind'] not in ('temporal_code','unanswerable_date'):
            continue
        if r['split'] not in ('dev','test'):
            continue
        relevant = set(r['relevant_doc_ids'])
        rank = next((i for i,x in enumerate(found,1) if x in relevant),None)
        if len(relevant)>1 or len(found)>1:
            raise ValueError('Expected one unique key')
        control.append(dict(r,retrieved=found,rank=rank,ndcg=float(rank==1),
                            known_positives_present=len(relevant),ranking_ms=0))
    runs['literal_code_date'] = control
    OUT.mkdir(exist_ok=True,parents=True)
    with (OUT/'rankings.jsonl').open('w') as f:
        for method, rows in runs.items():
            for r in rows:
                print(json.dumps(dict(method=method,**{k:r[k] for k in
                      ['id','split','kind','retrieved','rank','known_positives_present','ndcg']})),file=f)
    stats = {'dataset_sha256':digest,'records':len(records),
             'methods':{m:summarize(rows) for m,rows in runs.items()}}
    (OUT/'retrieval.json').write_text(json.dumps(stats,indent=2)+'\n')


if __name__=='__main__':
    main()
