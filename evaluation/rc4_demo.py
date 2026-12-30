"""Lecturer workflow demonstration on copies of historical test decks.
Actual acquisition/inference artifact is validated and replayed; no live API here.
"""
import argparse,json,subprocess,sys
from copy import deepcopy
from datetime import date
from hashlib import sha256
from html import escape
from pathlib import Path
from zipfile import ZipFile
from pptx import Presentation
from pjt05 import core,update
from pjt05.maintenance import decide,verified_source,select_route
from pjt05.semantic import S,R,U
from evaluation.rc4_live import BASE,HISTORY,ROOT

def inputs(acquisition,result):
    for k,path in [('cases_sha256',BASE/'cases.json'),('sources_sha256',BASE/'sources.json'),('history_sha256',HISTORY/'versioned-sources.json')]:
        if result[k]!=sha256(path.read_bytes()).hexdigest():raise ValueError('frozen input changed: '+k)
    cases=core.read_json(BASE/'cases.json')['cases'];rules=core.read_json(BASE/'sources.json');hist=core.read_json(HISTORY/'versioned-sources.json')
    day=date.fromisoformat(acquisition['day']);rows={r['id']:r for r in result['rows']}
    selected={}
    for c in cases:
        ok=c['kind']=='change' and all(verified_source(hist[c[key]],acquisition['history'].get(c[key],{}),day) for key in ('history','old_source'))
        state,proposal=decide(c,rules[c['source']],acquisition['sources'].get(c['source'],{}),acquisition['audit'].get(c['source'],{}),rows[c['id']+'-old'],rows.get(c['id']+'-new',{}),ok,day)
        if state=='candidate': selected[c['id']]=proposal
        saved=next(x for x in result['decisions'] if x['id']==c['id'])
        if saved['state']!=state or saved['proposal']!=proposal:raise ValueError('saved decision does not match source and predictions')
    return cases,selected

def seed(topic,cases,history):
    record=core.read_json(ROOT/f'evidence/replay/{topic}-research.json')
    for c in cases:
        cid=c['target'];old=deepcopy(history[c['old_source']])
        record['sources'][old['source_id']]=old
        i=next(i for i,x in enumerate(record['cards']) if x['id']==cid)
        fields={'claim':c['old'],'source_id':old['source_id'],'title':c['title'],
                'exercise':'旧版と現行版の公式資料の差を比較する。','check':'現行版で使える機能は何か。'}
        record['cards'][i].update(fields);record['generated_draft']['cards'][i].update(fields)
        record['generated_draft']['checks'][i].update(claim=c['old'],source_id=old['source_id'],url=old['url'],locator=old['locator'],status=U,reason='歴史的比較用。旧資料の記述の欠如では旧主張を確定しない。',matched_note_index=None,method='historical-test')
    record['historical_test_only']=True;core.seal(record);return record

def run(acquisition,result,out,template=None):
    cases,selected=inputs(acquisition,result);checks=[]
    for topic in ('git','agents'):
        current=[c for c in cases if c['kind']=='change' and c['topic']==topic and c['id'] in selected]
        if not current:continue
        d=out/topic;d.mkdir();record=seed(topic,current,acquisition['history'])
        core.write_json(d/'historical-record.json',record)
        opts=['--template',template.resolve()] if template else ['--public-demo']
        def cmd(*a,allowed=(0,)):
            r=subprocess.run([sys.executable,'-m','pjt05',*map(str,a)],cwd=ROOT,capture_output=True,text=True)
            if r.returncode not in allowed:raise ValueError(r.stderr[-1500:]+r.stdout[-500:])
            return r
        cmd('workflow',topic,*opts,'--record',d/'historical-record.json','--output',d/'initial',allowed=(0,2))
        ppt=d/'initial/draft'/f'{topic}.pptx';mp=d/'initial/draft'/f'{topic}-claim-map.json'
        mapping=core.read_json(mp);deck=Presentation(ppt);ids=[c['target'] for c in current]
        untouched=next(k for k in mapping['claims'] if k not in ids and not mapping['claims'][k]['pptx'].get('visual') and not mapping['claims'][k]['pptx'].get('execution'))
        n=mapping['claims'][untouched]['pptx']['slide_number'];sh=next(s for s in deck.slides[n-1].shapes if s.name=='claim:'+untouched)
        sh.text_frame.paragraphs[0].runs[0].text+='（講師追記）'
        original=d/'lecturer-edited.pptx';deck.save(original)
        original_hash=sha256(original.read_bytes()).hexdigest()
        updates={'schema_version':1,'topic':topic,'research_mode':'live','claims':{c['target']:selected[c['id']] for c in current}}
        core.write_json(d/'evidence.json',updates)
        cmd('workflow',topic,'--pptx',original,'--claim-map',mp,'--evidence',d/'evidence.json','--output',d/'preview')
        plan=core.read_json(d/'preview/update-plan.json')
        assert all(r['state']=='ready' for r in plan['candidates']),plan
        cmd('update-apply','--pptx',original,'--claim-map',mp,'--new-evidence',d/'evidence.json','--plan',d/'preview/update-plan.json','--output',d/'applied',*[x for k in ids for x in ('--claim-id',k)])
        updated=d/'applied/lecturer-edited-updated.pptx'
        after=core.read_json(d/'applied/claim-map.json');diff=core.read_json(d/'applied/diff.json')
        with ZipFile(original) as a,ZipFile(updated) as b:
            assert set(a.namelist())==set(b.namelist())
            parts=[p for p in a.namelist() if a.read(p)!=b.read(p)]
        assert set(parts)<=set(diff['target_package_parts'])
        assert all(mapping['claims'][k]==after['claims'][k] for k in mapping['claims'] if k not in ids)
        assert untouched in after['manual_conflicts']
        assert sha256(original.read_bytes()).hexdigest()==original_hash
        conflict=Presentation(original);target=ids[0];n=mapping['claims'][target]['pptx']['slide_number']
        next(s for s in conflict.slides[n-1].shapes if s.name=='claim:'+target).text='講師が修正'
        assert update.plan(conflict,mapping,updates)['candidates'][0]['state']=='conflict'
        conflicting=d/'conflict.pptx';conflict.save(conflicting)
        bad=cmd('update-apply','--pptx',conflicting,'--claim-map',mp,'--new-evidence',d/'evidence.json','--plan',d/'preview/update-plan.json','--output',d/'blocked','--claim-id',target,allowed=(1,))
        assert not (d/'blocked').exists()
        assert all(after['claims'][k]['claim']==updates['claims'][k]['claim'] and after['claims'][k]['verdict']['status']==S for k in ids)
        checks.append({'topic':topic,'slides':len(Presentation(updated).slides),'selected':ids,'changed_parts':parts,'other_claims_unchanged':27-len(ids),'original_unchanged':True,'unrelated_teacher_edit_preserved':untouched,'target_conflict_blocked':True,'distribution_ready':False})
    report={'mode':'actual recorded source/model results; no API during deck demo','cases':len(cases),'changes_candidate':len(selected),'topics':checks,'distribution_ready':False}
    core.write_json(out/'verification.json',report)
    links=''.join(f'<h2>{escape(r["topic"])}</h2><ol><li><a href="{r["topic"]}/initial/index.html">旧資料・講師の確認</a></li><li><a href="{r["topic"]}/preview/index.html">一次資料と更新候補の確認</a></li><li><a href="{r["topic"]}/applied/diff.md">講師が選択した差分</a></li><li><a href="{r["topic"]}/applied/review.html">更新後の確認（配布保留）</a></li></ol>' for r in checks)
    (out/'index.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><title>講師向け教材メンテナンス</title><h1>講師向け教材メンテナンス実証</h1><p>歴史的な主張を含む評価用教材です。実講師による承認ではなく、選択操作を再現しました。配布は保留です。</p>'+links+'<p><a href="verification.json">検証明細</a></p></html>',encoding='utf-8')
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--template',type=Path);a=p.parse_args()
    if a.out.resolve().is_relative_to(ROOT):p.error('new output outside repo required')
    a.out.mkdir(parents=True,exist_ok=False);print(run(core.read_json(a.input/'acquisition.json'),core.read_json(a.input/'result.json'),a.out,a.template))
if __name__=='__main__':main()
