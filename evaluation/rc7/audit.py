"""Recompute public source joins and URL overlap without copying course files."""
import csv,sys,hashlib
from pathlib import Path
from pjt05 import core
ROOT=Path(__file__).resolve().parents[2]
def score(body,all_urls):
    with (ROOT/'evaluation/rc6_followup/holdout.tsv').open() as f:
        cases={r['id']:r for r in csv.DictReader(f,delimiter='\t')}
    out={}
    for key,exclude in [('frozen',set()),('body',body),('including_notes',all_urls)]:
        ids=[i for i,r in cases.items() if r['url'] in exclude]
        runs=[]
        for name in ['result','repeat-result']:
            data=core.read_json(ROOT/f'evidence/rc6-followup/{name}.json')
            assert {x['id'] for x in data['rows']}==set(cases) and len(data['rows'])==len(cases)==24
            rows=[r for r in data['rows'] if r['id'] not in ids]
            assert all(r['gold']==cases[r['id']]['gold'] for r in rows)
            runs.append({m:sum((r[m]['status'] if isinstance(r[m],dict) else r[m])==r['gold'] for r in rows) for m in ['baseline','model_a','model_b','selective']})
        out[key]=dict(excluded=ids,overlap=sorted({cases[i]['url'] for i in ids}),n=len(rows),runs=runs)
    return out
def audit(d,dest):
    meta=core.read_json(ROOT/'evidence/rc7/titles.json')
    result=[];body=set();all_urls=set();seen=set()
    for t in ('git','agents'):
        rec=core.read_json(d/('git.json' if t=='git' else 'change/candidate.json'))
        cov=core.read_json(d/('git/git-coverage.json' if t=='git' else 'change/applied-coverage.json'))
        for i,c in enumerate(rec['cards']):
            cid=c['id'];sid=c['source_id'];s=rec['sources'][sid];body.add(s['url'])
            for j,f in enumerate([dict(source_id=sid,source=s,claim=c['claim'],status=rec['generated_draft']['checks'][i]['status'],reason=rec['generated_draft']['checks'][i]['reason'])]+c.get('fact_supplements',[])):
                sid=f['source_id'];s=f['source'];u=s['url'];all_urls.add(u)
                if sid in seen:raise ValueError('duplicate source '+sid)
                seen.add(sid)
                items=[x for x in cov['items'] if x['related_claim']==cid and (x['text'].startswith('補足事実 ['+sid+']') if j else x['role']=='body')]
                assert len(items)==1
                x=items[0]
                assert x['url']==u and x['locator']==s['locator'] and x['source_id']==sid and f['claim'] in x['text']
                if j:assert x['priority']=='other_required'
                date=s['retrieved_at']
                result.append(dict(claim_id=cid if not j else cid+'/'+str(j),source_id=sid,url=u,locator=s['locator'],**meta[u],recorded_date=date[:10],original_timestamp=date if 'T' in date else None,slide=x['slide'],element=x['id'],priority=x['priority'],original=x['status'],decision=f['status'],reason=f['reason'],summary=f['claim']))
    assert len(result)==80 and len(seen)==80
    dest.mkdir(exist_ok=True,parents=True)
    core.write_json(dest/'sources.json',result)
    core.write_json(dest/'overlap.json',score(body,all_urls))
if __name__=='__main__': audit(Path(sys.argv[1]),Path(sys.argv[2]))
