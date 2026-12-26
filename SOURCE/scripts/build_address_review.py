"""Publish a sourced research overlay without mutating the frozen retrieval index."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'artifacts/review_2026-12-26'


def build():
    corrections = json.loads((ROOT/'SOURCE/evaluation/tourism_address_sources.json').read_text())
    pending = {item['name']:item for item in corrections}
    if len(pending)!=len(corrections):
        raise ValueError('duplicate correction')
    places, wards = [], {}
    with (ROOT/'data/structured_records.jsonl').open() as f:
        for r in map(json.loads,f):
            d = r['data']
            if r['record_type']=='tourism_place':
                places.append(r)
            if r['record_type']=='administrative_snapshot' and d['level']=='ward' and d['snapshot']=='current':
                wards[(d['name'].casefold(),d['province_name'].casefold())] = d['code']
    out = []
    for r in places:
        d = r['data']
        name = d['name']
        edit = pending.pop(name,None)
        current = d.get('current_address')
        url = d.get('current_address_source_url')
        ward = None
        precision = None
        if edit:
            assert not current and d.get('address_note')
            current, url, precision = edit['address'], edit['source'], edit['precision']
            parts = current.casefold().split(', ')
            assert parts[-1]==d['province_name'].casefold() and url.startswith('https://')
            ward = wards[(parts[-2],parts[-1])]
        if url and current:
            status = 'direct_source'
        elif current:
            status = 'inferred_needs_review'
        elif d.get('address_note'):
            status = 'missing_current'
        else:
            status = 'unverified_no_legacy_flag'
        out.append(dict(record_id=r['record_id'],name=name,original=d.get('address'),
                        original_source=r.get('source_url'),status=status,
                        current_or_candidate=current,current_source=url,matched_ward=ward,
                        precision=precision,new_source=bool(edit)))
    assert not pending and len(set(x['record_id'] for x in out))==len(out)==451
    return out


if __name__=='__main__':
    out = build()
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'tourism_addresses.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in out))
    print(Counter(r['status'] for r in out))
