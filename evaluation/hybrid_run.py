"""Frozen multi-passage assessment. Gemini auditor is blind to all labels and predictions."""
import argparse,csv,hashlib,json,random,sys
from collections import Counter
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit, urlunsplit
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pjt05 import core,grounded,hybrid
from pjt05.live import Gemini
from evaluation.run import freeze
from evaluation.grounded_run import write_lecture_records

S,R,U=core.STATUSES
AUDIT_PROMPT=(
 'あなたは評価データの独立した採点者。主張と保存された一次資料要点だけから、'
 '主張全体の根拠が十分なら支持される、明示的に両立不能なら支持されない、'
 '記載不足・部分支持・曖昧な条件・矛盾する要点なら確認できない。'
 '推測や外部知識を使わない。特に情報がないことを反証にしない。'
 '各主張に関係する要点番号を示し、判定理由を具体的に説明。JSONのみ。')


class CheckpointGemini:
    """Reuse successful responses only for the identical model, prompt and input."""

    def __init__(self, client, directory):
        self.client = client
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.reused = 0
        self.splits = 0

    def ask(self, instruction, data, *, schema=None):
        fingerprint = grounded.digest([self.client.model, instruction, data, schema])
        path = self.directory / f'{fingerprint}.json'
        if path.exists():
            saved = core.read_json(path)
            if saved.get('request_sha256') != fingerprint or not isinstance(saved.get('response'), dict):
                raise ValueError(f'チェックポイントが不正です: {path.name}')
            self.reused += 1
            return saved['response']

        try:
            response = self.client.ask(instruction, data, schema=schema)
        except ValueError as error:
            # A repeatedly unavailable batch can still succeed as smaller requests.
            if str(error) != 'Gemini APIがHTTP 503を返しました' or len(data) < 2:
                raise
            columns = schema.get('properties', {}) if isinstance(schema, dict) else {}
            if (len(columns) != 1 or schema.get('required') != list(columns)
                    or not isinstance(data, list)):
                raise
            column, array = next(iter(columns.items()))
            if array.get('type') != 'array' or array.get('minItems') != len(data) or array.get('maxItems') != len(data):
                raise
            self.splits += 1
            midpoint = len(data) // 2
            parts = []
            for batch in (data[:midpoint], data[midpoint:]):
                size = len(batch)
                batch_schema = dict(schema, properties={
                    column: dict(array, minItems=size, maxItems=size),
                })
                part = self.ask(instruction, batch, schema=batch_schema)
                if set(part) != {column} or not isinstance(part[column], list) or len(part[column]) != size:
                    raise ValueError('再試行したバッチの応答件数が一致しません')
                parts.extend(part[column])
            response = {column: parts}
        temporary = path.with_suffix('.tmp')
        core.write_json(temporary, {'request_sha256': fingerprint, 'response': response})
        temporary.replace(path)
        return response


def dataset():
    for line in (ROOT/'evaluation/hybrid/frozen.sha256').read_text().splitlines():
        h,p=line.split(); assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h
    olddev,oldtest=freeze();old_urls={x['url'] for x in olddev+oldtest}
    rows=[]
    with (ROOT/'evaluation/hybrid/holdout.txt').open(encoding='utf8') as fp:
        for i,line in enumerate(csv.reader(fp,delimiter='|')):
            if not i: continue
            topic,url,section,*rest=line
            assert url not in old_urls and len(rest)==9
            notes=rest[:3]
            for j,claim in enumerate(rest[3:]):
                # Rotate passages independently of labels so position does not reveal label.
                n=notes[:];random.Random(901+i*6+j).shuffle(n)
                source=dict(url=url,locator=section,notes=n)
                card=dict(id=f'h{i:02d}-{j+1}',slide=1,claim=claim,source_id='source')
                rows.append((dict(id=card['id'],topic=topic,gold=(S,R,U)[j//2],split='holdout'),card,{'sources':{'source':source}}))
    assert len(rows)==120 and len({c['claim'] for _,c,_ in rows})==120
    assert all(Counter(m['gold'] for m,_,_ in rows if m['topic']==t)==dict.fromkeys((S,R,U),20) for t in core.TOPICS)
    for t in core.TOPICS:
        record=core.read_json(ROOT/'evidence/replay'/f'{t}-research.json')
        core.validate_record(record,t)
        cards,checks=core.draft_from_record(record)
        for c,h in zip(cards,checks,strict=True):
            rows.append((dict(id=c['id'],topic=t,historical=h['status'],split='lecture'),c,record))
    random.Random(521228).shuffle(rows)
    out=[]
    for i,(m,c,r) in enumerate(rows):
        c=dict(c,id=f'v{i+1:03d}')
        out.append((m,grounded.prepare(c,r),c,r))
    return out

def blind_audit(rows,llm):
    indices=list(range(len(rows)));random.Random(881927).shuffle(indices)
    payload=[];mapping={}
    for i,j in enumerate(indices):
        r=rows[j][1];q=grounded.locator_input(r); q['id']=f'a{i+1:03d}'
        mapping[q['id']]=j;payload.append(q)
    result={}
    for start in range(0,len(payload),8):
        batch=payload[start:start+8]
        raw=llm.ask(AUDIT_PROMPT,batch,schema=core.response_rows('verdicts',grounded.VERIFY_PROPERTIES,len(batch)))
        by=grounded.by_id(raw,'verdicts',[p['id'] for p in batch])
        for p in batch:
            a=by.get(p['id'],{});ids=a.get('passage_ids');status=a.get('status');reason=a.get('reason')
            valid=status in core.STATUSES and isinstance(reason,str) and bool(reason.strip()) and grounded.valid_ids(ids,{x['id'] for x in p['passages']}) and (status==U or bool(ids))
            result[mapping[p['id']]]={'status':status if valid else None,'ids':ids if valid else [],'reason':reason if valid else 'invalid'}
    return [result[i] for i in range(len(rows))]

def write_hybrid_records(out,rows,data,model):
    write_lecture_records(out,rows,data,model)
    for t in core.TOPICS:
        path=out/f'{t}-grounded-record.json'
        rec=core.read_json(path);rec['hybrid_policy']=hybrid.POLICY;core.seal(rec)
        core.draft_from_record(rec)
        core.write_json(out/f'{t}-hybrid-record.json',rec)
        path.unlink()

def count_metrics(rows,key):
    # Consensus subset can omit classes. Avoid division by zero.
    m=[[sum(r['gold']==a and r[key]==b for r in rows) for b in (S,R,U)] for a in (S,R,U)]
    div=lambda n,d:n/d if d else None
    return dict(n=len(rows),correct=sum(m[i][i] for i in range(3)),accuracy=div(sum(m[i][i] for i in range(3)),len(rows)),
        confusion=m,false_support=m[1][0]+m[2][0],support_recall=div(m[0][0],sum(m[0])),
        refutation_recall=div(m[1][1],sum(m[1])),unknown_recall=div(m[2][2],sum(m[2])),
        support_review=div(m[0][1]+m[0][2],sum(m[0])))

def normalize_url(url):
    """Keep scheme, path, query and version; only normalize host case and fragment."""
    p=urlsplit(url)
    return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path,p.query,''))


def sensitivity(rows, hold_urls, lecture_urls):
    overlap=sorted(set(map(normalize_url,hold_urls.values())) & set(map(normalize_url,lecture_urls)))
    excluded=sorted(cid for cid,url in hold_urls.items() if normalize_url(url) in overlap)
    if set(hold_urls)!={r['id'] for r in rows} or len(rows)!=len(hold_urls):
        raise ValueError('holdout ID mismatch')
    filtered=[r for r in rows if r['id'] not in excluded]
    return dict(normalization='lowercase scheme/authority; remove fragment; preserve path/query/version',
                overlapping_urls=overlap,excluded_ids=excluded,
                excluded_groups=sorted({cid.rsplit('-',1)[0] for cid in excluded}),
                full={k:count_metrics(rows,k) for k in ('single','grounded','hybrid')},
                excluded={k:count_metrics(filtered,k) for k in ('single','grounded','hybrid')})


def replay_sensitivity():
    # dataset verifies frozen SHA first; derive URLs from the same source records used for prediction.
    inputs=dataset()
    hold={m['id']:r['sources'][c['source_id']]['url'] for m,_,c,r in inputs if m['split']=='holdout'}
    lecture=[r['sources'][c['source_id']]['url'] for m,_,c,r in inputs if m['split']=='lecture']
    path=ROOT/'evaluation/hybrid/live/live-holdout.tsv'
    with path.open(encoding='utf8') as f:
        rows=list(csv.DictReader(f,delimiter='\t'))
    gold={m['id']:m['gold'] for m,_,_,_ in inputs if m['split']=='holdout'}
    if any(gold.get(r['id'])!=r['gold'] for r in rows):
        raise ValueError('frozen labels mismatch')
    result=sensitivity(rows,hold,lecture)
    paths=[path,ROOT/'evaluation/hybrid/holdout.txt',ROOT/'evaluation/hybrid/frozen.sha256',
           ROOT/'evaluation/hybrid/live/live-lecture.tsv',*(ROOT/'evidence/replay'/f'{t}-research.json' for t in core.TOPICS)]
    result.update(input_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
                  lecture_scope='54 claim sources in frozen replay records',api_calls=0,
                  anchors_note='74/74 measures attached/traceable evidence IDs, not semantic correctness')
    return result


def summarize(rows,audit,single,ground,hyb):
    rr=[]
    for (meta,r,_,_),a,s,g,h in zip(rows,audit,single,ground,hyb,strict=True):
        rr.append(dict(**meta,session_id=r['id'],audit=a['status'],audit_ids=a['ids'],audit_reason=a['reason'],
            offline=r['base']['status'],single=s['status'],grounded=g['status'],hybrid=h['status'],
            single_note=s.get('matched_note_index'),grounded_ids=[p['id'] for p in g['grounded']['passages']],
            hybrid_ids=[p['id'] for p in h['grounded']['passages']],hybrid_state=h['hybrid']['state'],
            atom_status=h['hybrid'].get('atom_status'),atom_relations=[a['relation'] for a in h['hybrid']['atoms']]))
    keys=['offline','single','grounded','hybrid']
    hold=[x for x in rr if x['split']=='holdout'];lect=[x for x in rr if x['split']=='lecture']
    consensus=[x for x in hold if x['audit']==x['gold']]
    return dict(policy=hybrid.POLICY,n_holdout=len(hold),n_lecture=len(lect),
        input_sha256=grounded.digest([grounded.locator_input(r) for _,r,_,_ in rows]),
        audit_agree=len(consensus),audit_invalid=sum(x['audit'] is None for x in hold),
        results={k:count_metrics(hold,k) for k in keys},consensus={k:count_metrics(consensus,k) for k in keys},
        topic={t:{k:count_metrics([x for x in hold if x['topic']==t],k) for k in keys} for t in core.TOPICS},
        lecture={k:dict(Counter(x[k] for x in lect)) for k in ['historical','audit',*keys]},
        anchors={k:{'definite':sum(x[k]!=U for x in hold),'located':sum(x[k]!=U and bool(x[k+'_ids']) for x in hold)} for k in ('grounded','hybrid')},
        rows=rr, sensitivity=sensitivity(hold,
            {m["id"]:r["sources"][c["source_id"]]["url"] for m,_,c,r in rows if m["split"]=="holdout"},
            [r["sources"][c["source_id"]]["url"] for m,_,c,r in rows if m["split"]=="lecture"]))

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True)
    p.add_argument('--replay-sensitivity',action='store_true')
    p.add_argument('--model',default='gemini-3.1-flash-lite')
    p.add_argument('--audit-model',default='gemini-3.5-flash-lite')
    p.add_argument('--max-calls',type=int,default=115);p.add_argument('--max-audit-calls',type=int,default=30)
    a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=True)
    if a.replay_sensitivity:
        result=replay_sensitivity();core.write_json(out/'sensitivity.json',result);return
    rows=dataset();combined={'sources':{}};cards=[]
    for _,r,c,rec in rows:
        combined['sources'][c['id']]=rec['sources'][c['source_id']]
        cards.append(dict(c,source_id=c['id']))
    start=perf_counter();usage={}
    def stage(name,llm,func):
        before=llm.calls;tokens=dict(llm.usage);t=perf_counter()
        checkpoint=CheckpointGemini(llm,out/'checkpoint'/name)
        try:
            data=func(checkpoint)
            core.write_json(out/f'{name}.json',data)
            return data
        finally:
            usage[name]={'calls':llm.calls-before,'tokens':{k:v-tokens.get(k,0) for k,v in llm.usage.items()},
                         'seconds':round(perf_counter()-t,3),'model':llm.model,
                         'reused_responses':checkpoint.reused,'split_batches':checkpoint.splits}
            core.write_json(out/'usage.json',usage)
            print(name,usage[name],flush=True)
    judge=Gemini(a.audit_model,a.max_audit_calls)
    audit=stage('audit',judge,lambda client:blind_audit(rows,client))
    llm=Gemini(a.model,a.max_calls)
    single=stage('single',llm,lambda client:core.check_cards(cards,combined,client))
    # Batches of 8 reduce calls. The historical grounded run used batches of 6.
    ground=stage('grounded',llm,lambda client:grounded.run(cards,combined,client,batch_size=8))
    hyb=stage('hybrid',llm,lambda client:hybrid.run(cards,combined,client,prior=single,batch_size=6))
    result=summarize(rows,audit,single,ground,hyb)
    result.update(usage=usage,seconds=round(perf_counter()-start,3))
    write_hybrid_records(out,rows,hyb,llm.model)
    core.write_json(out/'result.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':main()
