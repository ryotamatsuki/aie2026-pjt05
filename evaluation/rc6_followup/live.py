"""Blind, preregistered public-only holdout; the course PDF never leaves the workstation."""
import argparse,csv,hashlib,json
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit
from pjt05 import core
from pjt05.live import Gemini
from pjt05.research import Tavily,clean_url
from pjt05.semantic import S,R,U
from evaluation.rc3_current import infer,evaluate
from evaluation.rc6.live import discovered
ROOT=Path(__file__).parent
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
 cases=list(csv.DictReader((ROOT/'holdout.tsv').open(),delimiter='\t'));assert len(cases)==24
 previous=set(x['url'].rstrip('/') for x in csv.DictReader((ROOT.parent/'rc6/claims.tsv').open(),delimiter='\t'))
 urls=list(dict.fromkeys(x['url'] for x in cases));assert not previous.intersection(u.rstrip('/') for u in urls)
 search=Tavily(14,False);discovery={}
 for url in urls:
  try:
   found=[u for x in search.search(url+' official documentation',[urlsplit(url).hostname]) if isinstance(x,dict) and (u:=clean_url(x.get('url')))]
   discovery[url]={'matched':discovered(url,found),'urls':found}
  except (ValueError,OSError) as e:discovery[url]={'error':type(e).__name__}
 core.write_json(a.out/'discovery.json',dict(calls=search.calls,checked_at=datetime.now(timezone.utc).isoformat(),rows=discovery,scope='public metadata only'))
 sources={r['id']:{'notes':[r['note']]} for r in cases}
 inputs=[{'id':r['id'],'claim':r['claim'],'sources':[r['id']],'gold':r['gold']} for r in cases]
 ma=Gemini('gemini-3.1-flash-lite',10);mb=Gemini('gemini-3.5-flash-lite',10)
 rows=evaluate(inputs,sources,infer(inputs,sources,ma),infer(inputs,sources,mb))
 for r in rows:
  r['selective']=r['agreement']
  if r['selective']==S and (not set(r['model_a']['ids'])&set(r['model_b']['ids']) or r['baseline']==R):r['selective']=U
 metrics={}
 for method in ('baseline','model_a','model_b','selective'):
  def pred(r):return r[method]['status'] if isinstance(r[method],dict) else r[method]
  metrics[method]={'total':len(rows),'correct':sum(pred(r)==r['gold'] for r in rows),'false_support':sum(pred(r)==S and r['gold']!=S for r in rows),'false_hold':sum(pred(r)==U and r['gold']!=U for r in rows)}
 core.write_json(a.out/'result.json',dict(hash=hashlib.sha256((ROOT/'holdout.tsv').read_bytes()).hexdigest(),urls=urls,disjoint_from_rc6_body=True,llm_calls=[ma.calls,mb.calls],metrics=metrics,rows=rows,limits='investigator-frozen labels, two same-provider models, source disjoint only from RC6 body URLs; no human gold'))
 print(json.dumps({"metrics":metrics,"search_calls":search.calls,"matches":sum(x.get("matched",False) for x in discovery.values()),"llm_calls":[ma.calls,mb.calls]},ensure_ascii=False))
if __name__=='__main__':main()
