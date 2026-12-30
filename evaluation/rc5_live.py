"""Explicit bounded Tavily rediscovery of actual lecture sources.
Search results are discovery only. Never ingest snippets/raw text or
send course template/slide data. Exact approved versioned acquisition is
separate and only for the existing review ledger.
"""
import argparse
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.parse import urlsplit
from pjt05 import core, versioned
from pjt05.research import Tavily,clean_url
from evaluation.rc3_current import acquire,BASE
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    results=[];calls={}
    for topic in ('git','agents'):
        audit=core.read_json(ROOT/f'evidence/rc5/{topic}-audit.json')
        urls={s['url']:s['title'] for r in audit['slides'] for s in r['sources']}
        search=Tavily(20,False)
        for url,title in urls.items():
            try:
                found=search.search(url+' '+title,[urlsplit(url).hostname])
                candidates=[u for x in found if isinstance(x,dict) and (u:=clean_url(x.get('url')))]
                match=any(u.rstrip('/')==url.rstrip('/') for u in candidates)
                results.append({'topic':topic,'url':url,'state':'matched' if match else 'not-matched','candidates':candidates})
            except (ValueError,OSError) as e:results.append({'topic':topic,'url':url,'state':'failed','error':type(e).__name__})
        calls[topic]=search.calls
    core.write_json(a.out/'discovery.json',{'mode':'Tavily discovery only, no source body retrieved by Tavily','calls':calls,'rows':results})
    day=datetime.now(timezone(timedelta(hours=9))).date()
    client=versioned.Contents();searchers={t:Tavily(12,False) for t in ('git','agents')}
    sources,attempts=acquire(core.read_json(BASE/'sources.json'),day,searchers,client)
    core.write_json(a.out/'acquisition.json',{'day':str(day),'sources':sources,'audit':attempts,'search_calls':{t:s.calls for t,s in searchers.items()},'github_calls':client.calls})
    print('discovery matched',sum(x['state']=='matched' for x in results),'of',len(results),'approved acquisition',len(sources))
    return 0 if sources else 2
if __name__=='__main__':raise SystemExit(main())
