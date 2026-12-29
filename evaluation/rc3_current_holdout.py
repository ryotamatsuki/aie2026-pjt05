"""Broad replay: blind current dual-model method on frozen RC2 120 cases.
No previous prediction or gold label in any model input. Source notes are
frozen; this is not new-source retrieval or a fresh human gold benchmark.
"""
import argparse,csv
from pathlib import Path
from pjt05 import core
from pjt05.live import Gemini
from evaluation.hybrid_run import dataset,replay_sensitivity
from evaluation.rc3_current import infer,evaluate,S,R,U,ROOT
def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    rows=[];sources={};mapping={}
    for meta,prepared,card,rec in dataset():
        if meta['split']!='holdout':continue
        k=card['id'];sources[k]={'notes':rec['sources'][card['source_id']]['notes']}
        rows.append({'id':k,'claim':card['claim'],'sources':[k],'gold':meta['gold']});mapping[k]=meta['id']
    a_model=Gemini('gemini-3.1-flash-lite',25);b_model=Gemini('gemini-3.5-flash-lite',25)
    a_pred=infer(rows,sources,a_model);b_pred=infer(rows,sources,b_model)
    result=evaluate(rows,sources,a_pred,b_pred)
    previous={r['id']:r for r in csv.DictReader((ROOT/'evaluation/hybrid/live/live-holdout.tsv').open(),delimiter='\t')}
    excluded=set(replay_sensitivity()['excluded_ids'])
    for r in result:
        i=mapping[r['id']];r['frozen_id']=i;r['prior_independent_audit']=previous[i]['audit']
        r['prior_single']=previous[i]['single'];r['prior_grounded']=previous[i]['grounded'];r['prior_hybrid']=previous[i]['hybrid']
    stats={}
    for label,group in [('all120',result),('url_excluded108',[r for r in result if r['frozen_id'] not in excluded]),('prior_audit_agreed',[r for r in result if r['gold']==r['prior_independent_audit']])]:
        stats[label]={}
        for m in ('model_a','model_b','agreement','prior_single','prior_grounded','prior_hybrid'):
            def pred(x):return x[m]['status'] if isinstance(x[m],dict) else x[m]
            def valid(x):return x['adjudicated'] if m=='agreement' else x[m]['valid'] if isinstance(x[m],dict) else True
            stats[label][m]={'n':len(group),'correct':sum(valid(x) and pred(x)==x['gold'] for x in group),'false_support':sum(pred(x)==S and x['gold']!=S for x in group),'unadjudicated':sum(not valid(x) for x in group)}
    core.write_json(a.out/'holdout.json',{'rows':result,'stats':stats,'calls':[a_model.calls,b_model.calls],
       'limits':['frozen provisional labels, not human gold','prior independent audit shares model family with model B; audit and prior outputs not model inputs','development source URL overlap excluded separately','method not tuned to results']})
    return 0 if all(r['adjudicated'] for r in result) else 2
if __name__=='__main__':raise SystemExit(main())
