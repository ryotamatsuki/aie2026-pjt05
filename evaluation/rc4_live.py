"""Actual Tavily discovery, release preflight, historical and current fetches.
Frozen reviewed notes only; blind model inputs do not include expected labels.
"""
import argparse
from random import Random
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from pathlib import Path
from pjt05 import core,versioned
from pjt05.research import Tavily
from pjt05.live import Gemini
from pjt05.maintenance import decide,verified_source
from evaluation.rc3_current import acquire,infer,evaluate,ROOT
from evaluation.rc3_versioned import BASE as HISTORY
BASE=ROOT/'evaluation/rc4'

def run(out):
    day=datetime.now(timezone(timedelta(hours=9))).date()
    rules=core.read_json(BASE/'sources.json')
    cases=core.read_json(BASE/'cases.json')['cases']
    historical=core.read_json(HISTORY/'versioned-sources.json')
    client=versioned.Contents();searchers={t:Tavily(12,False) for t in ('git','agents')}
    sources,audit=acquire(rules,day,searchers,client)
    history={};failures={}
    for k in sorted({c[x] for c in cases if c['kind']=='change' for x in ('history','old_source')}):
        try: history[k]=versioned.checked_evidence(historical[k],client.fetch(historical[k],day),day,method='official historical Contents REST')
        except (ValueError,OSError,TypeError,KeyError) as e: failures[k]=type(e).__name__
    core.write_json(out/'acquisition.json',{'day':str(day),'sources':sources,'audit':audit,'history':history,'history_failures':failures,'search_calls':{t:s.calls for t,s in searchers.items()},'github_calls':client.calls})
    rows=[]
    for c in cases:
        rows.append({'id':c['id']+'-old','claim':c['old'],'sources':[c['source']]})
        if c['kind']=='change':rows.append({'id':c['id']+'-new','claim':c['new'],'sources':[c['source']]})
    a=Gemini('gemini-3.1-flash-lite',10);b=Gemini('gemini-3.5-flash-lite',10)
    # Hide old/new labels and randomize order before both models see inputs.
    shuffled=rows.copy();Random(20261230).shuffle(shuffled)
    mapping={f'q{i:02d}':r['id'] for i,r in enumerate(shuffled,1)}
    blinded=[dict(r,id=f'q{i:02d}') for i,r in enumerate(shuffled,1)]
    outputs=evaluate(blinded,sources,infer(blinded,sources,a),infer(blinded,sources,b))
    by={mapping[r['id']]:dict(r,id=mapping[r['id']],blind_id=r['id']) for r in outputs}
    outputs=[by[r['id']] for r in rows];result=[]
    for c in cases:
        ok=c['kind']=='change' and all(verified_source(historical[c[k]],history.get(c[k],{}),day) for k in ('history','old_source'))
        state,proposal=decide(c,rules[c['source']],sources.get(c['source'],{}),audit.get(c['source'],{}),by[c['id']+'-old'],by.get(c['id']+'-new',{}),ok,day)
        result.append({'id':c['id'],'state':state,'proposal':proposal,'history_verified':ok})
    core.write_json(out/'result.json',{'cases_sha256':sha256((BASE/'cases.json').read_bytes()).hexdigest(),'sources_sha256':sha256((BASE/'sources.json').read_bytes()).hexdigest(),'history_sha256':sha256((HISTORY/'versioned-sources.json').read_bytes()).hexdigest(),'rows':outputs,'decisions':result,'calls':[a.calls,b.calls],'blinding':'neutral randomized row IDs; correction and old claims may use the same source; no labels','distribution_ready':False})
    print('sources',len(sources),'history',len(history),'states',[(x['id'],x['state']) for x in result])
    return 0 if all(r['state'] in ('candidate','unchanged','review') for r in result) else 2

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);return run(a.out)
if __name__=='__main__':raise SystemExit(main())
