"""Bounded public discovery and exact licensed document recheck.
No course PDF/slide/notes enters CI; probes are independently phrased public topics.
An unapproved source remains pending, not a fact verdict. No raw content saved.
"""
import argparse,csv,hashlib,json,re
from base64 import b64decode
from datetime import datetime,timezone,date
from pathlib import Path
from pjt05 import core,versioned
from pjt05.research import Tavily,clean_url
from pjt05.live import Gemini
from pjt05.semantic import S,R,U
from evaluation.rc3_current import infer,evaluate
ROOT=Path(__file__).parent
URL='https://github.com/openclaw/docs/blob/main/docs/concepts/memory.md'
API=versioned.API+'/repos/openclaw/docs/contents/'
# Approved exact paths only; MIT documentation, GitHub read endpoint, no raw redistribution.
PERMISSION={'method':'github-contents-read','license':'MIT','license_url':'https://github.com/openclaw/docs/blob/main/LICENSE','terms':versioned.TERMS,'endpoint_docs':versioned.DOCS,'reviewed':'2026-12-30','expires':'2027-01-29','paths':['LICENSE','docs/concepts/memory.md'],'allow_raw_llm':False}
OLD='OpenClawの安定版2026.12.15より後ではDreamingが廃止された。'
NEW='OpenClawのDreamingは廃止変更を含むビルドでは使えず、含まないビルドでは引き続き対応する。'
def fetch(client,path):
    if path not in PERMISSION['paths']:raise ValueError('unapproved path')
    endpoint=API+path+'?ref=main';client._check_robots(endpoint)
    obj=json.loads(client._get(endpoint,300_000))
    if obj.get('path')!=path or obj.get('type')!='file' or obj.get('encoding')!='base64':raise ValueError('unexpected content')
    data=b64decode(''.join(obj['content'].split()),validate=True)
    if len(data)!=obj['size'] or hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()!=obj['sha']:raise ValueError('bad blob')
    return data,obj['sha']
def extract(data):
    """Recognize exact known semantics; unseen wording triggers review, not hallucination."""
    lines=data.decode('utf-8').splitlines()
    i=next((i for i,x in enumerate(lines) if x.strip()=='## Existing Dreaming data'),None)
    if i is None:raise ValueError('section missing')
    j=next((j for j in range(i+1,len(lines)) if lines[j].startswith('## ')),len(lines))
    s=' '.join(' '.join(lines[i+1:j]).split())
    if re.search(r'Dreaming is removed from builds that include the retirement change\. Builds that do not include that change still support it\.',s):
        return {'kind':'build-scoped','claim':NEW,'note':'Dreaming availability depends on whether the installed build contains the retirement change; builds without that change remain supported. The stable and beta links are historical guides, not a universal version cutoff.','locator':f'Existing Dreaming data, L{i+1}–{min(i+4,j)}'}
    if re.search(r'Dreaming is removed after stable `2026\.12\.15` and beta `2026\.12\.18-beta\.1`',s):
        return {'kind':'version-scoped','claim':OLD,'note':'Dreaming is removed after stable 2026.12.15 and beta 2026.12.18-beta.1, according to the current documentation.','locator':f'Existing Dreaming data, L{i+1}–{min(i+4,j)}'}
    raise ValueError('unrecognized wording; manual review required')
def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    now=datetime.now(timezone.utc);day=now.date()
    if not date.fromisoformat(PERMISSION['reviewed'])<=day<=date.fromisoformat(PERMISSION['expires']):raise ValueError('permission expiry')
    t=Tavily(16); rows=[]
    for r in csv.DictReader((ROOT/'probes.tsv').open(),delimiter='\t'):
        try:
            urls=[u for x in t.search(r['query'],[r['domain']]) if isinstance(x,dict) and (u:=clean_url(x.get('url')))]
            rows.append(dict(id=r['id'],urls=urls,status=U,reason='candidate discovery only; exact acquisition permission and adequate primary evidence not established'))
        except (ValueError,OSError) as e:rows.append(dict(id=r['id'],urls=[],status=U,reason='search failed: '+str(e)[:100]))
    discovered=[]
    try:discovered=[u for x in t.search('OpenClaw memory documentation Dreaming retirement builds existing Dreaming data',['github.com','docs.openclaw.ai']) if isinstance(x,dict) and (u:=clean_url(x.get('url')))]
    except (ValueError,OSError):pass
    client=versioned.Contents(5); source=None; preds=[]; state='review'
    try:
        lic,licsha=fetch(client,'LICENSE')
        if not lic.startswith(b'MIT License'):raise ValueError('license changed')
        raw,blob=fetch(client,'docs/concepts/memory.md');fact=extract(raw)
        source=dict(fact,url=URL,title='OpenClaw Memory',blob_sha=blob,sha256=hashlib.sha256(raw).hexdigest(),license_blob=licsha,retrieved_at=now.isoformat(),permission=PERMISSION)
        # Independent judgments on paraphrased public notes only.
        inputs=[{'id':'new','claim':fact['claim'],'sources':['memory']},{'id':'old-cutoff','claim':OLD,'sources':['memory']}]
        sources={'memory':{'notes':[fact['note']]}}
        m1=Gemini('gemini-3.1-flash-lite',5);m2=Gemini('gemini-3.5-flash-lite',5)
        preds=evaluate(inputs,sources,infer(inputs,sources,m1),infer(inputs,sources,m2))
        source['llm_calls']=[m1.calls,m2.calls]
        if preds[0]['agreement']==S:state='candidate' if fact['claim']!=OLD else 'unchanged'
    except (ValueError,OSError,KeyError,TypeError) as e:state='review';source_error=str(e)[:150]
    result=dict(checked=now.isoformat(),search_calls=t.calls,github_calls=client.calls,probes=rows,discovered=discovered,source=source,predictions=preds,state=state,old=OLD,source_error=locals().get('source_error'),distribution_ready=False)
    core.write_json(a.out/'result.json',result);print(json.dumps({'state':state,'search_calls':t.calls,'github_calls':client.calls,'probes':len(rows),'found':sum(bool(r['urls']) for r in rows),'source_error':result['source_error'],'predictions':[x['agreement'] for x in preds]},ensure_ascii=False))
if __name__=='__main__':main()
