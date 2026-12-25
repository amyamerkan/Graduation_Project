import json,sys,pathlib,collections,math,statistics,hashlib
from pathlib import Path
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root/'SOURCE/src'))
from vn_assistant.cross_check import CrossChecker,render_fact_claim
data=[r['data'] for r in map(json.loads,open(root/'data/structured_records.jsonl')) if r['record_type']=='administrative_snapshot' and r['data']['snapshot_date']=='2025-07-01' and len(r['data']['code'])==5]

from collections import Counter
data.sort(key=lambda x:x['code'])
assert len({r['code'] for r in data})==len(data)==3321
def claim(f):
 fields=['name','code']
 return dict(mode='fact',text=render_fact_claim(f,fields),evidence_ids=['E01'],fields=fields,fact_checks=[dict(evidence_id='E01',field=k,value=f[k]) for k in fields])
check=CrossChecker()
out={}
for i,r in enumerate(data):
 a={k:r[k] for k in ['name','code']}
 b=dict(a,code=data[(i+1)%len(data)]['code'])
 evidence=dict(id='E01',kind='kg',facts=a,text=claim(a)['text'],source_verified=False)
 for name,c,e in [
 ('control',claim(a),evidence),
 ('text',dict(claim(a),text=claim(b)['text']),evidence),
 ('value',dict(claim(a),fact_checks=claim(b)['fact_checks']),evidence),
 ('both',claim(b),evidence),
 ('extra',dict(claim(a),text=claim(a)['text']+' Được thành lập năm 1999.'),evidence),
 ('missing',dict(claim(a),evidence_ids=['E99']),evidence),
 ('stale',claim(a),dict(evidence,current_facts=b)),
 ('shared',claim(b),dict(evidence,facts=b,text=claim(b)['text'])),
 ('shared_name',claim(dict(a,name='Tên giả định')),dict(evidence,facts=dict(a,name='Tên giả định'),text=claim(dict(a,name='Tên giả định'))['text'])),
 ('repair',claim(b),dict(evidence,facts=b,text=claim(b)['text'],current_facts=a)),
 ('other',claim({k:data[(i+1)%len(data)][k] for k in ['name','code']}),evidence)]:
  res=check.verify([c],[e])
  out.setdefault(name,Counter())[res['status']]+=1
print(out)
report={'claims':out,'retrieval':{},'answers':{}}
from statistics import mean
A=root/'artifacts'
E=A/'research_expansion_2026-10-30'
for corpus in ['existing','expanded']:
 D=json.load(open(E/(corpus+'_experiment_details.json')))
 def rr(x):
  return next((1/i for i,z in enumerate(x['retrieved'][:10],1) if z in x['relevant_doc_ids']),0.)
 def get(m):return {x['id']:x for x in D[m] if x['split']=='test' and x['relevant_doc_ids']}
 B=get('dense_e5');H=get('proposed_temporal_province_rrf')
 assert len(B)==188 and all(B.keys()==get(m).keys() for m in D)
 results={m:mean(map(rr,get(m).values())) for m in D}
 groups={}
 for label,ids in [('code',[k for k in B if B[k]['kind']=='temporal_code']),('rest',[k for k in B if B[k]['kind']!='temporal_code']),('all',list(B))]:
  diff=[rr(H[k])-rr(B[k]) for k in ids]
  groups[label]=dict(n=len(ids),hybrid=mean(rr(H[k]) for k in ids),e5=mean(rr(B[k]) for k in ids),delta=mean(diff),wins=sum(x>0 for x in diff),ties=diff.count(0),losses=sum(x<0 for x in diff))
 x,y=groups['code']['delta'],groups['rest']['delta']
 report['retrieval'][corpus]=dict(mrr=results,groups=groups,break_even=-y/(x-y))
q=A/'qa_2026-12-22'
def cases(name):return {x['question']:x for x in json.load(open(q/('official_'+name+'.json')))['details']}
a,b=cases('first_run'),cases('text_only')
assert len(a)==60 and a.keys()==b.keys()
for label,keys in [('all',list(a)),('answerable',[k for k in a if not a[k]['refuse']]),('count',[k for k in a if a[k]['group'].startswith('đếm')]),('other_answerable',[k for k in a if not a[k]['refuse'] and not a[k]['group'].startswith('đếm')])]:
 v=Counter((a[k]['outcome']=='correct',b[k]['outcome']=='correct') for k in keys)
 i,j=v[True,False],v[False,True]
 report['answers'][label]=dict(n=len(keys),both=v[True,True],only_full=i,only_text=j,neither=v[False,False],p=min(1,2*sum(math.comb(i+j,z) for z in range(min(i,j)+1))/2**(i+j)))
report['sha256']={str(f.relative_to(root)):hashlib.sha256(f.read_bytes()).hexdigest() for f in [root/'data/structured_records.jsonl',root/'SOURCE/src/vn_assistant/cross_check.py',*sorted(E.glob('*_experiment_details.json')),q/'official_first_run.json',q/'official_text_only.json']}
Path('ket_qua.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
