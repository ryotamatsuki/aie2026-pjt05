"""P1 real-version pilot. Frozen historical cases; never distributed as lessons."""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, sys
from zipfile import ZipFile
from pptx import Presentation
from pjt05 import core, update, versioned
from pjt05.semantic import judge, S, R, U

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'evaluation/rc3/roadmap'
SOURCES={'git-change':'git-new','git-stable':'git-add','git-insufficient':'git-new',
         'agents-change':'agents-new','agents-stable':'agents-loop','agents-insufficient':'agents-loop'}
OLD={'git-change':'git-old','agents-change':'agents-old'}
FILES={'git-new':0,'git-add':1,'git-old':3,'agents-new':4,'agents-loop':5,'agents-old':7}
TARGET={'git':'git-12','agents':'agents-11'}

def source_snapshot(rules, source_dir=None):
    api=versioned.Contents(); ev={}; failures={}
    for sid,rule in rules.items():
        try:
            if source_dir is None:
                b=api.fetch(rule,datetime.now(timezone(timedelta(hours=9))).date()); method='GitHub Contents REST API'
            else:
                b=(source_dir/f'source-{FILES[sid]}.txt').read_bytes(); method='GitHub connector Contents API; verified downloaded bytes'
            ev[sid]=versioned.checked_evidence(rule,b,datetime.now(timezone(timedelta(hours=9))).date(),method=method)
        except (ValueError,OSError,KeyError,TypeError) as e:
            failures[sid]=type(e).__name__ # no external raw error or payload
    return ev,failures,api.calls

def adjudicate(cases,evidence):
    rows=[]
    for c in cases:
        src=evidence.get(SOURCES[c['id']])
        old=evidence.get(OLD.get(c['id'],''))
        decision=judge(c['claim'],src) if src else None
        old_d=judge(c['claim'],old) if old else None
        rows.append({'id':c['id'],'topic':c['topic'],'kind':c['kind'],'claim':c['claim'],
                 'old_status':old_d.status if old_d else U,'new_status':decision.status if decision else U,
                 'reason':decision.reason if decision else '原資料未取得',
                 'source':src,'old_source':old,'expected_hypothesis':c['expected_new'],
                 'matches_hypothesis':bool(src and decision.status==c['expected_new']),
                 'adjudication_scope':'curated notes at pinned releases, not independent general accuracy'})
    return rows

def historical_record(topic,old,claim,cid):
    r=core.read_json(ROOT/f'evidence/replay/{topic}-research.json')
    r['sources'][old['source_id']]=deepcopy(old)
    i=next(i for i,c in enumerate(r['cards']) if c['id']==cid)
    r['cards'][i].update(claim=claim,source_id=old['source_id'])
    r['generated_draft']['cards'][i].update(claim=claim,source_id=old['source_id'])
    r['generated_draft']['checks'][i].update(claim=claim,source_id=old['source_id'],url=old['url'],
        locator=old['locator'],status=U,reason='歴史的評価専用：旧版に記載がないだけでは否定・支持を確定しない',matched_note_index=None,method='historical-case')
    r['historical_test_only']=True;core.seal(r);return r

def patch_pilot(case,ev,template=None):
    topic=case['topic'];cid=TARGET[topic];old=ev.get(OLD[case['id']]);new=ev.get(SOURCES[case['id']])
    if not old or not new:return {'topic':topic,'state':'unadjudicated'}
    # The versioned note/contradiction was curated from the source, not generated
    # from the expected label. Never assert the old unsupported negative is true.
    if judge(case['claim'],new).status!=R or judge(case['correction'],new).status!=S:
        return {'topic':topic,'state':'review'}
    with TemporaryDirectory() as tmp:
        d=Path(tmp);rec=historical_record(topic,old,case['claim'],cid)
        core.write_json(d/'record.json',rec)
        opts=['--template',str(template.resolve())] if template else ['--public-demo']
        subprocess.run([sys.executable,'-m','pjt05',topic,*opts,'--no-visuals','--record',str(d/'record.json'),
                        '--output',str(d/'before')],check=True,capture_output=True,cwd=ROOT)
        ppt=d/'before'/f'{topic}.pptx';mapping=core.read_json(d/'before'/f'{topic}-claim-map.json')
        deck=Presentation(ppt)
        changes={'schema_version':1,'topic':topic,'research_mode':'live',
                 'claims':{cid:{'claim':case['correction'],'evidence':new}}}
        plan=update.plan(deck,mapping,changes)
        row=plan['candidates'][0]
        if row['state']!='ready':return {'topic':topic,'state':row['state'],'reason':row['reason']}
        revised,parts,diff=update.apply(deck,mapping,plan,[cid])
        unrelated=[k for k in mapping['claims'] if k!=cid and mapping['claims'][k]!=revised['claims'][k]]
        slide=mapping['claims'][cid]['pptx']['slide_number']
        bad=[p for p in parts if not (p==f'ppt/slides/slide{slide}.xml' or p==f'ppt/slides/_rels/slide{slide}.xml.rels')]
        conflict=Presentation(ppt)
        next(s for s in conflict.slides[slide-1].shapes if s.name==f'claim:{cid}').text='講師が編集'
        conflict_state=update.plan(conflict,mapping,changes)['candidates'][0]['state']
        return {'topic':topic,'state':'applied-to-test-deck','target':cid,'slide':slide,'before':case['claim'],
            'after':revised['claims'][cid]['claim'],'source':new['url'],'unrelated_claims_changed':len(unrelated),
            'unexpected_parts_changed':bad,'parts_changed':sorted(parts),'patch_count':len(diff),
            'lecturer_edit':conflict_state,'distribution_ready':False,'old_reference':old['url'],
            'scope':'historical evaluation deck generated with actual source versions, not a previous real course deck'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--source-dir',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--template',type=Path)
    a=p.parse_args()
    if a.out.exists() or a.out.resolve().is_relative_to(ROOT):p.error('new output directory outside repo')
    a.out.mkdir(parents=True)
    rules=core.read_json(BASE/'versioned-sources.json')
    cases=core.read_json(BASE/'cases.json')['cases']
    ev,failed,calls=source_snapshot(rules,a.source_dir)
    result={'protocol_sha256':sha256((BASE/'protocol.json').read_bytes()).hexdigest(),
            'cases_sha256':sha256((BASE/'cases.json').read_bytes()).hexdigest(),
            'source_count':len(rules),'verified_sources':len(ev),'source_failures':failed,'api_calls_in_process':calls,
            'raw_source_saved_publicly':False,'llm_calls':0,'rows':adjudicate(cases,ev),
            'patches':[patch_pilot(c,ev,a.template) for c in cases if c['kind']=='historical-change'],
            'distribution_ready':False,'mode':'live source version pilot' if not a.source_dir else 'actual connector-retrieved source bytes; checked replay',
            'limits':['curated notes and case-specific contradictions; not independent predictive accuracy','old absence not proof','no latest-version claim','no actual instructor time']}
    core.write_json(a.out/'result.json',result)
    print({k:result[k] for k in ('verified_sources','source_failures','patches')})
    return 0 if not failed and all(x['state']=='applied-to-test-deck' for x in result['patches']) else 2
if __name__=='__main__':sys.exit(main())
