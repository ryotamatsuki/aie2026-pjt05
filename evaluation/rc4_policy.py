"""Replay the frozen 120/108 set without changing any standard verdict."""
from pathlib import Path
from collections import Counter
from pjt05 import core
from pjt05.maintenance import select_route
from pjt05.semantic import S,R,U
from evaluation.hybrid_run import dataset,replay_sensitivity
ROOT=Path(__file__).resolve().parents[1]
def run():
    list(dataset()) # frozen integrity checks
    source=core.read_json(ROOT/'evidence/rc3/current/broad-holdout.json')
    excluded=set(replay_sensitivity()['excluded_ids'])
    rows=[]
    for row in source['rows']:
        standard=row['prior_single']
        route=select_route(standard)
        rows.append({'id':row['frozen_id'],'gold':row['gold'],'standard':standard,'route':route,'rc4':standard,'alternative_agreement':row['agreement']})
    stats={}
    for key,subset in [('all120',rows),('url_excluded108',[r for r in rows if r['id'] not in excluded])]:
        stats[key]={'n':len(subset),'standard_correct':sum(r['standard']==r['gold'] for r in subset),'rc4_correct':sum(r['rc4']==r['gold'] for r in subset),'changed':sum(r['standard']!=r['rc4'] for r in subset),'false_support':sum(r['rc4']==S and r['gold']!=S for r in subset),'routes':dict(Counter(r['route'] for r in subset))}
    return {'mode':'frozen predicted labels, no new inference','stats':stats,'rows':rows,'limits':'routing does not improve standard accuracy; stale and critical metadata not present for all frozen items; not actual instructor time'}
if __name__=='__main__':core.write_json(ROOT/'evidence/rc4/policy.json',run())
