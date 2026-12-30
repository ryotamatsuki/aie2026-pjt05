"""Bounded live discovery and blind evidence-note comparison. Public claims only.
Source notes are investigator paraphrases of public documentation, never PDF text.
A URL result is discovery, not semantic or freshness proof.
"""
import argparse,csv,hashlib,json
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime,timezone
from pjt05.research import Tavily,clean_url
from pjt05.live import Gemini
from pjt05.semantic import S,R,U
from pjt05 import core
from evaluation.rc3_current import infer,evaluate
ROOT=Path(__file__).resolve().parent

def load():
    rows=list(csv.DictReader((ROOT/'claims.tsv').open(),delimiter='\t'))
    assert len(rows)==54 and len({r['id'] for r in rows})==54
    sources={r['id']:{'notes':[r['note']]} for r in rows}
    cases=list(csv.DictReader((ROOT/'challenge.tsv').open(),delimiter='\t'))
    inputs=[{'id':r['id'],'claim':r['claim'],'sources':[r['id']]} for r in rows]
    inputs += [{'id':r['id'],'claim':r['claim'],'sources':[r['source']],'gold':r['gold']} for r in cases]
    return rows,sources,inputs

def discovered(url,found):
    a=urlsplit(url)
    for u in found:
        b=urlsplit(u)
        if a.hostname==b.hostname and a.path.rstrip('/').removesuffix('.html')==b.path.rstrip('/').removesuffix('.html'):return True
    return False

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True,type=Path);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    rows,sources,inputs=load()
    search=Tavily(50,False);d={}
    for url in dict.fromkeys(r['url'] for r in rows):
        host=urlsplit(url).hostname
        try:
            result=search.search(url+' official documentation',[host])
            found=[u for r in result if isinstance(r,dict) and (u:=clean_url(r.get('url')))]
            d[url]={'matched':discovered(url,found),'urls':found,'state':'searched'}
        except (ValueError,OSError) as e:d[url]={'state':'failed','error':str(e)[:100]}
    core.write_json(a.out/'discovery.json',{'source_urls':len(d),'calls':search.calls,'rows':d,'checked_at':datetime.now(timezone.utc).isoformat(),'scope':'metadata only; no raw or snippets'})
    a_model=Gemini('gemini-3.1-flash-lite',18);b_model=Gemini('gemini-3.5-flash-lite',18)
    first=infer(inputs,sources,a_model);second=infer(inputs,sources,b_model)
    results=evaluate(inputs,sources,first,second)
    # Selective policy: agreeing grounded models plus common citation for support,
    # never infer authority to distribute from this note-limited benchmark.
    for r in results:
        aa,bb=r['model_a'],r['model_b']
        r['selective']=r['agreement'] if r['agreement']!=S or set(aa['ids'])&set(bb['ids']) else U
        if r['baseline']==R and r['selective']==S:r['selective']=U
    stats={}
    cases=[r for r in results if 'gold' in r]
    for m in ('baseline','model_a','model_b','agreement','selective'):
        def pred(r):return r[m]['status'] if isinstance(r[m],dict) else r[m]
        stats[m]=dict(n=len(cases),correct=sum(pred(r)==r['gold'] for r in cases),
                      false_support=sum(pred(r)==S and r['gold']!=S for r in cases),
                      false_hold=sum(pred(r)==U and r['gold']!=U for r in cases),
                      unavailable=sum(not r['adjudicated'] for r in cases))
    core.write_json(a.out/'result.json',{'claims_sha256':hashlib.sha256((ROOT/'claims.tsv').read_bytes()).hexdigest(),'challenge_sha256':hashlib.sha256((ROOT/'challenge.tsv').read_bytes()).hexdigest(),'lecture':results[:54],'challenge':cases,'metrics':stats,'llm_calls':[a_model.calls,b_model.calls],'limits':'investigator-frozen labels, same provider two models, note-limited, not human gold or source disjoint'})
if __name__=='__main__':main()
