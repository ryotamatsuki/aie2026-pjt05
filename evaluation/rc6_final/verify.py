"""Local course-only final acceptance run.
Source receipt is a separate public-only live run. No course content sent.
This verifier demonstrates one bounded maintenance route, not arbitrary PDFs.
"""
import argparse,copy,hashlib,json,sys,subprocess
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
from pptx import Presentation
from pjt05 import core,coverage,compare,modules,reference,update,full_audit
from evaluation.rc6_followup.browser import generate
from evaluation.rc6_final.live import OLD,NEW,URL
ROOT=Path(__file__).resolve().parents[2]
def body_inventory(path,mp):
    m=core.read_json(mp); d=update.open_deck(path,m); rows=coverage.inventory(path,m)['items']; actual={}
    for cid,item in m['claims'].items():
        _,shapes=update.locate(d,item,cid); update.check_generated_note(d,m,item)
        x=[x for x in rows if x['role']=='body' and x['related_claim']==cid]
        if len(x)!=1 or x[0]['text']!=shapes['claim'].text:raise ValueError('body extraction mismatch')
        actual[cid]=x[0]['text']
    return m,actual
def propose(record,m,actual,live):
    source=live.get('source') or {}; preds=live.get('predictions',[])
    if live.get('state')!='candidate' or source.get('url')!=URL or source.get('kind')!='build-scoped' or source.get('claim')!=NEW or not source.get('sha256') or len(preds)!=2:
        raise ValueError('no supported changed-source receipt')
    if preds[0].get('claim')!=NEW or preds[0].get('agreement')!=core.STATUSES[0] or not all(preds[0].get(k,{}).get('valid') and preds[0][k]['status']==core.STATUSES[0] and 'memory:1' in preds[0][k].get('ids',[]) for k in ('model_a','model_b')):
        raise ValueError('independent new wording not supported')
    if preds[1].get('claim')!=OLD or preds[1].get('agreement')!=core.STATUSES[1] or not all(preds[1].get(k,{}).get('valid') and preds[1][k]['status']==core.STATUSES[1] and 'memory:1' in preds[1][k].get('ids',[]) for k in ('model_a','model_b')):
        raise ValueError('old scope not independently contradicted')
    targets=[cid for cid,c in actual.items() if c==OLD and m['claims'][cid]['evidence']['url']==URL]
    if len(targets)!=1:raise ValueError('exact target not unique')
    cid=targets[0];r=copy.deepcopy(record);core.validate_record(r,r['topic']);r.pop('integrity',None);r.pop('hybrid_policy',None);r.pop('grounded_policy',None)
    i=next(i for i,c in enumerate(r['cards']) if c['id']==cid)
    c=r['cards'][i]
    if c['claim']!=OLD:raise ValueError('record/deck mismatch')
    sid='openclaw-build-recheck'
    r['sources'][sid]=dict(title=source['title'],url=URL,locator='Existing Dreaming data',retrieved_at=source['retrieved_at'],primary=True,notes=[source['note']],source_blob=source['blob_sha'],source_sha256=source['sha256'])
    c.update(claim=NEW,source_id=sid,learning_cue='導入版・ビルドに廃止変更が含まれるかを確認する。旧版ガイドの版番号を全ビルド共通の境界と扱わない。')
    d=r['generated_draft'];d['cards'][i]=dict(c,slide=i+3)
    chk=core.check_card(d['cards'][i],r);chk.update(status=core.STATUSES[0],reason='現行公式資料のビルド条件と2モデルの支持を確認。旧版番号だけでは一般化しない。',matched_note_index=1,method='live-source-plus-dual-model')
    d['checks'][i]=chk;d['model']='saved record + exact live source maintenance receipt'
    core.seal(r);core.validate_record(r,r['topic']);core.draft_from_record(r)
    return cid,r
def counts(c):
    return dict(elements=len(c['items']),mandatory_occurrences=sum(v for k,v in c['priority_counts'].items() if k.endswith('_required')),mandatory_groups=sum(v for k,v in c['display_counts'].items() if k.endswith('_required')),recommended_groups=c['display_counts'].get('recommended',0),reference_groups=c['display_counts'].get('reference',0))
def mutation(path,mp,out):
    m=core.read_json(mp);d=Presentation(path)
    samples=[]
    # No execution of injected content. Two distinct notes, changed table,
    # changed exercise, and a modified body are all intentionally invalid.
    for j,txt in [(2,'2027年1月1日に必ず完了する（試験注入）'),(3,'git status --invalid は必ず成功する（試験注入）'),(5,'条件が異なる場合は実行しない（試験注入）')]:
        d.slides[j].notes_slide.notes_text_frame.add_paragraph().text=txt;samples.append(txt)
    t=next(s.table for sl in d.slides for s in sl.shapes if s.has_table)
    t.cell(0,0).text='999999（試験注入）';samples.append(t.cell(0,0).text)
    sl=d.slides[3]
    s=next(s for s in sl.shapes if s.has_text_frame and s.text.startswith('空のものと'))
    s.text='1回だけ実行すれば必ず成功（試験注入）';samples.append(s.text)
    # Actual body modification detected as conflict, not silently accepted.
    cid=next(iter(m['claims']));item=m['claims'][cid];pos=item['pptx']['elements']['claim'];s=next(s for s in d.slides[item['pptx']['slide_number']-1].shapes if s.shape_id==pos['shape_id']);s.text='不正な本文（試験注入）'
    m['manual_conflicts']={cid:'本文が元記録と不一致'}
    d.save(out)
    data=coverage.prioritize(coverage.inventory(out,m),m)
    results=[dict(text=v,detected=any(x['text']==v and x['priority']=='other_required' for x in data['items'])) for v in samples]
    results.append(dict(text='body conflict',detected=any(x['related_claim']==cid and x['priority']=='body_required' for x in data['items'])))
    return results
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('base','base-map','record','git','git-map','template','visuals','live','out','git-original','agents-original','git-correspondence','agents-correspondence'):p.add_argument('--'+k,required=True,type=Path)
    args=p.parse_args()
    for key,path in vars(args).items():setattr(args,key,path.resolve())
    out=compare.safe_out(args.out);out.mkdir(parents=True)
    initial={k:compare.digest(v) for k,v in vars(args).items() if k!='out'}
    bm,actual=body_inventory(args.base,args.base_map);gm,ga=body_inventory(args.git,args.git_map)
    live=core.read_json(args.live);r=core.read_json(args.record)
    inventories={}
    for t,pdf,corr,rec in [('git',args.git_original,args.git_correspondence,core.read_json(args.git_map.parent/'git-research.json')),('agents',args.agents_original,args.agents_correspondence,r)]:
        inv=reference.inspect_pdf(pdf);inv['correspondence']=reference.bind(inv,core.read_json(corr),rec);core.write_json(out/f'{t}-inventory.json',inv);inventories[t]=len(inv['pages'])
    stage={'source_receipt_sha256':compare.digest(args.live),'input_pages':inventories,'extracted_body':{'git':len(ga),'agents':len(actual)},'probes':len(live['probes']),'input_hashes':initial}
    # Same two decks, before ranking versus ranked mandatory groups.
    from pjt05 import execution,notes
    cgs=[coverage.prioritize(coverage.inventory(p,m),m,execution.verify(p,m),notes.verify(p,m)) for p,m in [(args.git,gm),(args.base,bm)]]
    stage['same_input_review']={k:sum(counts(c)[k] for c in cgs) for k in counts(cgs[0])}
    mut=mutation(args.git,args.git_map,out/'mutation-test.pptx');stage['mutation']={'detected':sum(x['detected'] for x in mut),'total':len(mut),'rows':mut}
    try:
        cid,r2=propose(r,bm,actual,live)
    except ValueError as e:
        stage.update(state='no-ready-change',reason=str(e),distribution_ready=False);core.write_json(out/'verification.json',stage);return
    c,cm=generate(r2,out/'candidate',args.template,args.visuals)
    plan=modules.preview(args.base,args.base_map,c,cm,out/'preview')
    if len(plan)!=1 or plan[0]['id']!=cid or plan[0]['state']!='candidate':raise ValueError('unintended candidates')
    receipt=dict(core.read_json(out/'preview/binding.json'),selected=[cid]);core.write_json(out/'test-selection.json',receipt)
    target=out/'applied.pptx';m,res=modules.apply(args.base,args.base_map,c,cm,receipt,target);core.write_json(out/'claim-map.json',m);core.write_json(out/'module-result.json',res)
    # Reject stale receipt (no write), re-evaluate target, prove all nonselected parts.
    stale=dict(receipt,base='0'*64)
    try:modules.apply(args.base,args.base_map,c,cm,stale,out/'bad.pptx')
    except ValueError:pass
    else:raise ValueError('stale receipt accepted')
    compare.recheck(target,out/'claim-map.json',out)
    with ZipFile(c) as a,ZipFile(target) as b:
        differences=[n for n in a.namelist() if a.read(n)!=b.read(n)]
    stage.update(state='verified',target=cid,selected_slide=plan[0]['slide'],nonselected_slides=29+30,applied=res,rendered_candidate_matches_package_except=differences,stale_rejected=True,distribution_ready=False,operator='test receipt; not lecturer approval',unchanged_inputs=all(compare.digest(vars(args)[k])==v for k,v in initial.items()))
    core.write_json(out/'verification.json',stage)
if __name__=='__main__':main()
