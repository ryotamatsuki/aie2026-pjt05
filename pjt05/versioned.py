"""Version-pinned, reviewed primary evidence from public repository Contents API.

This path is separate from webpage scraping and untrusted search snippets.
A human/operator-reviewed factual note is accepted only against the exact
file bytes already reviewed. No original source bytes are written publicly
or submitted to a model. The tag is not treated as proof of currentness.
"""
from __future__ import annotations
from datetime import date, datetime, timezone
from hashlib import sha1, sha256
from base64 import b64decode
import json
import re
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener
from urllib.robotparser import RobotFileParser
from urllib.error import HTTPError
from .live import RejectRedirect

UA = 'PJT05-Research/1.0'
API = 'https://api.github.com'
TERMS = 'https://docs.github.com/en/site-policy/github-terms/github-terms-of-service'
DOCS = 'https://docs.github.com/en/rest/repos/contents'
ALLOWED = {'git/git': ('Documentation/', 'command-list.txt', 'COPYING'),
           'openai/openai-agents-python': ('docs/', 'LICENSE')}
SAFE = re.compile(r'[A-Za-z0-9_.\-/]+')

def public_url(rule):
    repo, ref, path = (rule[k] for k in ('repo','ref','path'))
    if repo not in ALLOWED or not re.fullmatch(r'v[0-9]+(?:\.[0-9]+){1,3}', ref) or not SAFE.fullmatch(path):
        raise ValueError('unapproved repository or ref/path')
    if any(p in ('','.','..') for p in path.split('/')) or not any(path.startswith(x) if x.endswith('/') else path==x for x in ALLOWED[repo]):
        raise ValueError('unapproved path')
    return f'https://github.com/{repo}/blob/{ref}/{path}'

def validate_rule(rule, today):
    url = public_url(rule)
    if (rule.get('decision')!='allow' or rule.get('method')!='github-contents-read'
        or rule.get('url')!=url or rule.get('terms')!=TERMS or rule.get('endpoint_docs')!=DOCS
        or rule.get('allow_llm') is not False or rule.get('license') not in ('MIT','GPL-2.0-only')
        or not rule.get('permission_basis') or not rule.get('license_url')
        or not date.fromisoformat(rule['reviewed'])<=today<=date.fromisoformat(rule['expires'])
        or not re.fullmatch('[a-f0-9]{40}',rule.get('blob_sha',''))
        or not re.fullmatch('[a-f0-9]{64}',rule.get('content_sha256',''))):
        raise ValueError('missing or expired exact-source approval')
    return url

def stable_tag(rows):
    if not isinstance(rows,list) or len(rows)>12: raise ValueError('invalid tag list')
    tags=[x.get('name','') for x in rows if isinstance(x,dict)]
    tags=[x for x in tags if isinstance(x,str) and re.fullmatch(r'v[0-9]+(?:\.[0-9]+){1,3}',x)]
    if not tags: raise ValueError('no stable tag in returned page')
    return max(tags,key=lambda x:tuple(map(int,x[1:].split('.'))))

class Contents:
    def __init__(self, max_calls=16):
        if not 1<=max_calls<=16: raise ValueError('source call budget')
        self.max_calls=max_calls; self.calls=0; self.stop=False; self.robots=None
    def _get(self,url,max_bytes):
        if self.stop or self.calls>=self.max_calls: raise ValueError('source call budget/stop')
        self.calls+=1
        req=Request(url,headers={'User-Agent':UA,'Accept':'application/vnd.github+json'})
        try:
            with build_opener(RejectRedirect()).open(req,timeout=20) as r:
                b=r.read(max_bytes+1)
        except HTTPError as e:
            if e.code in (401,403,429): self.stop=True
            raise
        if len(b)>max_bytes: raise ValueError('source response too large')
        return b
    def _check_robots(self,url):
        if self.robots is None:
            self.robots=RobotFileParser()
            try:
                raw=self._get(API+'/robots.txt',50_000)
                self.robots.parse(raw.decode('utf-8').splitlines())
            except HTTPError as e:
                if e.code not in (404,410): raise
                self.robots.parse([])
        if not self.robots.can_fetch(UA,url): raise ValueError('robots prohibits requested API resource')
    def observed_stable(self,repo):
        # A new stable version is a re-review trigger, never auto-permission.
        if repo not in ALLOWED: raise ValueError('unapproved repository')
        url=f'{API}/repos/{repo}/tags?per_page=12'
        self._check_robots(url)
        rows=json.loads(self._get(url,300_000))
        return stable_tag(rows)
    def fetch(self,rule,today):
        validate_rule(rule,today)
        url=f"{API}/repos/{rule['repo']}/contents/{quote(rule['path'],safe='/')}?"+urlencode({'ref':rule['ref']})
        self._check_robots(url)
        obj=json.loads(self._get(url,300_000))
        if obj.get('type')!='file' or obj.get('path')!=rule['path'] or obj.get('encoding')!='base64' or obj.get('sha')!=rule['blob_sha']:
            raise ValueError('unexpected source version or file type')
        data=b64decode(''.join(obj['content'].split()),validate=True)
        if obj.get('size')!=len(data): raise ValueError('source size mismatch')
        return data

def checked_evidence(rule,data,today,*,method):
    url=validate_rule(rule,today)
    if not isinstance(data,bytes) or len(data)>200_000: raise ValueError('invalid document')
    git_hash=sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    if git_hash!=rule['blob_sha'] or sha256(data).hexdigest()!=rule['content_sha256']:
        raise ValueError('reviewed source changed; review required')
    lines=data.decode('utf-8').splitlines()
    spans=rule.get('spans',[])
    if not spans or any(not (isinstance(x,list) and len(x)==2 and 1<=x[0]<=x[1]<=len(lines)) for x in spans):
        raise ValueError('invalid source locator')
    notes=rule.get('notes',[])
    if not notes or any(not isinstance(n,str) or not n.strip() or len(n)>120 or '\n' in n for n in notes):
        raise ValueError('invalid independently reviewed notes')
    return {'source_id':'versioned-'+sha256(url.encode()).hexdigest()[:12], 'url':url,
            'title':rule['title'], 'locator':'; '.join(f'L{a}–{b}' for a,b in spans),
            'retrieved_at':datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'version':rule['ref'],'blob_sha':git_hash,'retrieved_text_sha256':sha256(data).hexdigest(),
            'primary':True,'notes':notes,'contradicts':rule.get('contradicts',[]),
            'permission_reviewed':rule['reviewed'],'permission_expires':rule['expires'],
            'license':rule['license'],'acquisition_method':method,'mode':'live',
            'currentness':'fixed historical version; not latest-version proof'}
