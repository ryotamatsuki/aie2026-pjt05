"""Live Tavily -> exact licensed upstream Contents -> two blind source judgments.
Only independently reviewed paraphrased notes leave the acquisition process.
No arbitrary web GET, no raw snippet or document in public results.
"""
import argparse, json, re
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from pjt05 import core, versioned
from pjt05.research import Tavily,clean_url
from pjt05.live import Gemini
from pjt05.semantic import judge,S,R,U

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'evaluation/rc3/current'
TARGETS={'git-03':['init','clone'],'git-06':['diff'],'git-10':['branch'],'git-12':['switch'],'git-13':['remote'],'git-14':['fetch'],'git-16':['merge'],
         'git-20':[],'git-24':[],'agents-03':[],'agents-05':['running'],'agents-19':[],'agents-20':[],'agents-24':['tracing'],'agents-27':['agents','running']}
def match(url,rule):
    u=clean_url(url)
    if not u:return False
    # Only approved canonical page or exact versioned source. No suffix/prefix ambiguity.
    if u.rstrip('/') in {x.rstrip('/') for x in [rule['url'],*rule['aliases']]} or u.endswith('.html') and u[:-5].rstrip('/') in {x.rstrip('/') for x in rule['aliases']}:
        return True
    # A historical result identifies the document family, never its current
    # content. We still fetch only the preapproved current upstream tag/path.
    for alias in rule['aliases']:
        if rule['repo']=='git/git' and re.fullmatch(re.escape(alias.rstrip('/'))+r'/[0-9]+(?:\.[0-9]+){1,3}(?:\.html)?/?',u):
            return True
    if rule['repo']=='openai/openai-agents-python':
        prefix='https://github.com/'+rule['repo']+'/blob/'
        if re.fullmatch(re.escape(prefix)+r'(?:main|v[0-9]+(?:\.[0-9]+){1,3}|[a-f0-9]{7,40})/'+re.escape(rule['path']),u):
            return True
    return False
def acquire(rules,day,searchers,client):
    sources={};audit={};observed={}
    for repo in sorted({r['repo'] for r in rules.values()}):
        try: observed[repo]=client.observed_stable(repo)
        except (ValueError,OSError,KeyError,TypeError): observed[repo]=None
    for k,rule in rules.items():
        if observed[rule['repo']]!=rule['ref']:
            audit[k]={'state':'version-review-required','observed_stable':observed[rule['repo']],'approved_ref':rule['ref'],'attempts':[]}
            continue
        topic='git' if rule['repo']=='git/git' else 'agents'
        s=searchers[topic]; rows=[]; matched=[]
        for query in [rule['aliases'][0]+' official documentation',rule['title']+' '+('git-scm.com' if topic=='git' else 'OpenAI Agents SDK official docs')]:
            if s.calls>=s.max_calls:break
            try:
                results=s.search(query,['git-scm.com','github.com'] if topic=='git' else ['openai.github.io','github.com'])
                urls=[u for x in results if isinstance(x,dict) and (u:=clean_url(x.get('url')))]
                matched.extend(u for u in urls if match(u,rule))
                rows.append({'query':query,'urls':urls,'matched':matched.copy()})
                if matched:break
            except (ValueError,OSError) as exc:
                rows.append({'query':query,'error':type(exc).__name__})
                break
        audit[k]={'attempts':rows,'state':'not-discovered','permission':rule['decision'],'expected_url':rule['url'],'observed_stable':observed[rule['repo']]}
        if not matched:continue
        try:
            raw=client.fetch(rule,day)
            ev=versioned.checked_evidence(rule,raw,day,method='Tavily canonical discovery -> official Contents REST')
            ev['currentness']='release pinned to observed tags on 2026-12-30; not future/latest proof'
            ev['discovered_url']=matched[0]
            ev['discovery_scope']='document family only; discovered version is not used as current evidence'
            sources[k]=ev;audit[k].update(state='retrieved',evidence=ev)
        except (ValueError,OSError,TypeError,KeyError) as e:
            audit[k].update(state='fetch-failed',error=type(e).__name__)
    return sources,audit
def payload(row,sources):
    return {'id':row['id'],'claim':row['claim'],'notes':[{'id':f'{k}:{i+1}','text':n} for k in row['sources'] if k in sources for i,n in enumerate(sources[k]['notes'])]}
def validate(row,ans):
    allowed={x['id'] for x in row['notes']}
    if not isinstance(ans,dict) or ans.get('status') not in (S,R,U) or not isinstance(ans.get('reason'),str):return {'status':U,'ids':[],'valid':False}
    ids=ans.get('ids')
    if not isinstance(ids,list) or not all(isinstance(i,str) and i in allowed for i in ids) or (ans['status']!=U and not ids):
        return {'status':U,'ids':[],'valid':False}
    return {'status':ans['status'],'ids':ids,'reason':ans['reason'][:240],'valid':True}
def infer(rows,sources,llm):
    available=[payload(x,sources) for x in rows if x['sources'] and all(k in sources for k in x['sources'])]
    out={}
    for i in range(0,len(available),8):
        batch=available[i:i+8]
        try:
            result=llm.ask('各主張を要点だけで独立判定する。支持されるには全要素と条件を根拠が支持、支持されないには明示矛盾、情報不足は確認できない。外部知識を使わない。各確定判定に実在する要点idを返す。',
             batch,schema=core.response_rows('rows',{'id':{'type':'string'},'status':{'type':'string','enum':[S,R,U]},'ids':{'type':'array','items':{'type':'string'}},'reason':{'type':'string'}},len(batch)))
            ans=result.get('rows',[]);ids=[x.get('id') for x in ans if isinstance(x,dict)]
            if len(ids)!=len(batch) or set(ids)!={x['id'] for x in batch}:raise ValueError('invalid ids')
            by={x['id']:x for x in ans}
            for x in batch:out[x['id']]=validate(x,by[x['id']])
        except (ValueError,OSError,TypeError,KeyError):
            for x in batch:out[x['id']]={'status':U,'ids':[],'valid':False}
    return out
def evaluate(rows,sources,first,second):
    result=[]
    for x in rows:
        p=payload(x,sources);avail=bool(x['sources']) and all(k in sources for k in x['sources'])
        baseline=judge(x['claim'],{'notes':[n['text'] for n in p['notes']]}).status if avail else U
        a=first.get(x['id'],{'status':U,'valid':False,'ids':[]});b=second.get(x['id'],{'status':U,'valid':False,'ids':[]})
        combined=a['status'] if avail and a['valid'] and b['valid'] and a['status']==b['status'] else U
        result.append(dict(x,available=avail,baseline=baseline,model_a=a,model_b=b,agreement=combined,
                           adjudicated=avail and a['valid'] and b['valid']))
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True,type=Path);p.add_argument('--keyless',action='store_true');a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    rules=core.read_json(BASE/'sources.json');cases=core.read_json(BASE/'cases.json')['cases']
    day=datetime.now(timezone(timedelta(hours=9))).date()
    searchers={t:Tavily(12,a.keyless) for t in ('git','agents')};client=versioned.Contents()
    sources,audit=acquire(rules,day,searchers,client)
    real=[]
    for t in ('git','agents'):
        r=core.read_json(ROOT/f'evidence/replay/{t}-research.json');cards,checks=core.draft_from_record(r)
        for c,k in zip(cards,checks):
            if k['status']!=S:real.append({'id':c['id'],'claim':c['claim'],'sources':TARGETS.get(c['id'],[]),'old_status':k['status']})
    rows=cases+real
    core.write_json(a.out/'acquisition.json',{'sources':sources,'audit':audit,'search_calls':{t:x.calls for t,x in searchers.items()},'github_calls':client.calls})
    m1=Gemini('gemini-3.1-flash-lite',14);m2=Gemini('gemini-3.5-flash-lite',14)
    first=infer(rows,sources,m1);second=infer(rows,sources,m2)
    results=evaluate(rows,sources,first,second)
    metrics={}
    for method in ('baseline','model_a','model_b','agreement'):
        def pred(x):return x[method]['status'] if isinstance(x[method],dict) else x[method]
        subset=results[:len(cases)]
        metrics[method]={'n':len(subset),'correct':sum(x['available'] and (method=='baseline' or (x['adjudicated'] if method=='agreement' else x[method]['valid'])) and pred(x)==x['gold'] for x in subset),'false_support':sum(pred(x)==S and x['gold']!=S for x in subset)}
    core.write_json(a.out/'result.json',{'cases_sha256':sha256((BASE/'cases.json').read_bytes()).hexdigest(),'sources_sha256':sha256((BASE/'sources.json').read_bytes()).hexdigest(),'metrics':metrics,'evaluation':results[:len(cases)],'lecture':results[len(cases):],'llm_calls':[m1.calls,m2.calls],'distribution_ready':False,'limits':['source-limited, researcher provisional labels; distinct models, same provider; no human judge','not source-disjoint','current release pins not perpetual freshness']})
    print('retrieved',len(sources),'of',len(rules),'metrics',metrics)
    return 0 if sources else 2
if __name__=='__main__':raise SystemExit(main())
