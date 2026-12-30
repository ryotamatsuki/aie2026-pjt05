"""Offline slide comparison and explicit selection for O-1.
The HTML never writes PPTX or approves distribution; it exports a bound
selection. The CLI recomputes the candidate plan and verifies original
file hashes before applying only ready choices.
"""
import argparse
import hashlib
import html
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from . import core, layout, update

ROOT=Path(__file__).resolve().parents[1]

def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def plan_digest(plan): return hashlib.sha256(json.dumps(plan,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def binding(pptx,map_path,evidence,plan):
    return {'schema_version':1,'deck_sha256':digest(pptx),'map_sha256':digest(map_path),'evidence_sha256':digest(evidence),'plan_sha256':plan_digest(plan)}
def selection(receipt,bound,ready):
    if not isinstance(receipt,dict) or set(receipt)!=(set(bound)|{'selected'}): raise ValueError('承認記録の形式が不正')
    if any(receipt.get(k)!=v for k,v in bound.items()): raise ValueError('原本または候補が変更されています')
    ids=receipt['selected']
    if not isinstance(ids,list) or not ids or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids) or not set(ids)<=set(ready): raise ValueError('適用可能なIDだけを選択してください')
    return ids

def safe_out(p):
    p=p.resolve()
    if p.exists() or p.is_relative_to(ROOT): raise ValueError('リポジトリ外の新規出力先を指定')
    return p

def prepare(pptx,map_path,evidence,out,audit_path=None):
    out=safe_out(out)
    mapping=core.read_json(map_path); deck=update.open_deck(pptx,mapping)
    plan=update.plan(deck,mapping,core.read_json(evidence))
    bound=binding(pptx,map_path,evidence,plan)
    audit=core.read_json(audit_path) if audit_path else None
    if audit is not None:
        audit_rows=validate_audit(audit,mapping,len(deck.slides))
    else: audit_rows={}
    out.mkdir(parents=True)
    core.write_json(out/'plan.json',plan);core.write_json(out/'binding.json',bound)
    before=layout.render(pptx,out/'before')
    ready=[r['claim_id'] for r in plan['candidates'] if r['state']=='ready']
    after=before
    if ready:
        revised,parts,_=update.apply(update.open_deck(pptx,mapping),mapping,plan,ready)
        with TemporaryDirectory() as tmp:
            patch=Path(tmp)/'preview.pptx';update.patch_archive(pptx,patch,parts)
            after=layout.render(patch,out/'after')
            # actual candidate slide images, never a generated mockup
            opened=update.open_deck(patch,revised)
            for cid in ready:
                item=revised['claims'][cid];_,shapes=update.locate(opened,item,cid)
                page=after[item['pptx']['slide_number']-1]
                def norm(value):return layout.normalized(value).replace('–','-').replace('−','-')
                source=norm(page.text_in(layout.rect(shapes['source'],6)))
                if norm(shapes['claim'].text) not in norm(page.text_in(layout.rect(shapes['claim'],6))) or any(norm(item['evidence'][k]) not in source for k in ('title','locator')):
                    raise ValueError('候補の描画から本文または出典を読み戻せません')

    by_slide={r['before']['pptx']['slide_number']:r for r in plan['candidates']}
    target={r['before']['pptx']['slide_number'] for r in plan['candidates'] if r['state']=='ready'}
    same=[i+1 for i,(a,b) in enumerate(zip(before,after)) if digest(a.png)==digest(b.png)]
    # A candidate may have identical pixels (e.g. link-only update), but
    # non-target image differences are always a blocker.
    if len(before)!=len(after) or any(i not in same for i in range(1,len(before)+1) if i not in target): raise ValueError('対象外の画面に差分があります')
    rows=[]
    esc=lambda x:html.escape(str(x),quote=True)
    def link(url):
        from urllib.parse import urlsplit
        z=urlsplit(url)
        if z.scheme!='https' or not z.hostname or z.username:raise ValueError('出典はHTTPSのみ')
        return esc(url)
    for i in range(1,len(before)+1):
        r=by_slide.get(i); ar=audit_rows.get(i,{})
        a=f'before/slide-{i:02d}.png';b=f'after/slide-{i:02d}.png' if ready else a
        state=r['state'] if r else ('review' if ar.get('old_verdict') in ('確認できない','支持されない') else ar.get('state','not-reviewed'))
        desc=esc(ar.get('reason',''))
        if ar.get('old_verdict'):desc+=' ｜ 元判定：'+esc(ar['old_verdict'])+' ｜ 現行資料の調査区分：'+esc(ar['state'])
        if ar.get('secondary_state'):desc+=' ｜ '+esc(ar['secondary_state'])
        detail=''
        if r:
            old,new=r['before'],r['after']
            detail=f'<p><b>旧本文：</b>{esc(old["claim"])}</p><p><b>新本文：</b>{esc(new["claim"])}</p><p>{esc(r["reason"])}</p><p><a href="{link(old["evidence"]["url"])}">旧出典</a> / <a href="{link(new["evidence"]["url"])}">新出典</a> {esc(new["evidence"]["locator"])}</p>'
        if ar.get('sources'):
            detail+='<p>現行資料：'+' / '.join(f'<a href="{link(s["url"])}">{esc(s["title"])}</a> {esc(s["locator"])}' for s in ar['sources'])+'</p>'
        choose=f'<label><input type="checkbox" value="{esc(r["claim_id"])}"> この候補を適用対象として選択</label>' if r and r['state']=='ready' else ''
        rows.append(f'<article data-state="{esc(state)}"><header><h2>スライド {i:02d}</h2><span>{esc(state)}</span></header><div class="pair"><figure><figcaption>変更前</figcaption><a href="{a}"><img src="{a}" loading="lazy" alt="変更前スライド {i}"></a></figure><figure><figcaption>変更候補</figcaption><a href="{b}"><img src="{b}" loading="lazy" alt="変更候補スライド {i}"></a></figure></div><p>{desc}</p>{detail}{choose}</article>')
    body=''.join(rows)
    token=json.dumps(bound,ensure_ascii=True).replace('<','\\u003c')
    (out/'index.html').write_text(f'''<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>講師用 更新比較</title>
<style>body{{margin:0;background:#eef3f5;color:#18334b;font:16px/1.6 system-ui,sans-serif}} main{{max-width:1200px;margin:auto;padding:24px}} h1{{margin-bottom:0}} .bar{{position:sticky;top:0;background:white;padding:16px;border:1px solid #cad8df;border-radius:8px;z-index:1;display:flex;gap:12px;flex-wrap:wrap;align-items:center}} article{{background:white;border:1px solid #d3e0e6;margin:20px 0;padding:20px;border-radius:12px}} header{{display:flex;justify-content:space-between;align-items:center}} header span{{background:#e2f1f0;color:#05666b;padding:4px 10px;border-radius:8px}} .pair{{display:grid;grid-template-columns:1fr 1fr;gap:14px}} figure{{margin:0}} img{{width:100%;border:1px solid #d3e0e6}} figcaption{{font-weight:bold}} button,select{{font:inherit;padding:8px 14px;border:1px solid #9aabb7;border-radius:6px}}button{{background:#007f80;color:white}}button:disabled{{opacity:.45}}label{{display:block;background:#e2f1f0;padding:12px}} @media(max-width:620px){{main{{padding:10px}} article{{padding:10px}} .pair{{gap:5px}}}}</style>
<main><h1>講義資料の更新比較</h1><p>元資料は変更しません。比較画像は実際のPPTX描画です。選択記録を保存し、適用CLIで再検証してください。配布は保留です。</p><div class="bar"><strong>{len(before)}枚 / 適用候補 {len(ready)}件</strong><select id="filter" aria-label="表示対象"><option value="all">全スライド</option><option value="ready">適用候補</option><option value="review">保留・要確認</option></select><span id="count">0件選択</span><button id="save" disabled>選択記録JSONを保存</button></div>{body}</main>
<script>const binding={token};const boxes=[...document.querySelectorAll('input[type=checkbox]')];const save=document.getElementById('save');function selected(){{return boxes.filter(x=>x.checked).map(x=>x.value)}}function refresh(){{document.getElementById('count').textContent=selected().length+'件選択';save.disabled=!selected().length}}boxes.forEach(x=>x.addEventListener('change',refresh));document.getElementById('filter').addEventListener('change',e=>{{document.querySelectorAll('article').forEach(x=>x.hidden=!(e.target.value==='all'||x.dataset.state===e.target.value||(e.target.value==='review'&&['conflict','not-reviewed','source-review','review'].includes(x.dataset.state))))}});save.addEventListener('click',()=>{{if(!selected().length)return;let a=document.createElement('a');let u=URL.createObjectURL(new Blob([JSON.stringify({{...binding,selected:selected()}},null,2)],{{type:'application/json'}}));a.href=u;a.download='approval.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}});</script></html>''',encoding='utf-8')
    result={'topic':mapping['topic'],'slides':len(before),'ready':ready,'same_pixels':same,'target_slides':sorted(target),'original_unchanged':digest(pptx)==bound['deck_sha256'],'distribution_ready':False}
    core.write_json(out/'verification.json',result)
    return result

def validate_audit(audit,mapping,n):
    if audit.get('topic')!=mapping['topic'] or not audit.get('checked_date'): raise ValueError('監査題材または確認日が不一致')
    rows=audit.get('slides',[])
    if len(rows)!=n or {r['slide'] for r in rows}!=set(range(1,n+1)): raise ValueError('全スライド監査が必要')
    claims={r['claim_id']:r for r in rows if r.get('claim_id')}
    if set(claims)!=set(mapping['claims']):raise ValueError('本文全主張の監査が必要')
    for cid,r in claims.items():
        m=mapping['claims'][cid]
        if r['claim']!=m['claim'] or r['slide']!=m['pptx']['slide_number']:raise ValueError('元主張またはスライド不一致')
        if r.get('state') not in ('unchanged','review','source-review','candidate') or not r.get('sources'):raise ValueError('根拠・判定不足')
    for r in rows:
        for s in r.get('sources',[]):
            from urllib.parse import urlsplit
            u=urlsplit(s['url'])
            if u.scheme!='https' or not u.hostname or u.username or not s.get('locator'):raise ValueError('不正な出典')
    return {r['slide']:r for r in rows}


def recheck(target,map_path,out):
    from . import execution, notes, coverage
    from .review import write_review
    m=core.read_json(map_path)
    ex=execution.verify(target,m)
    no=notes.verify(target,m) if m.get('speaker_notes') else None
    core.write_json(out/'execution-report.json',ex)
    if no:core.write_json(out/'notes-report.json',no)
    html=out/'review.html'
    write_review(html,m['title'],m,ex,no,coverage=True)
    coverage.publish(target,m,html,execution_report=ex,notes_report=no)
    result={'execution_failures':sum(ex['counts'][s] for s in ('failed','blocked','unavailable')),
            'note_conflicts':no['counts']['conflict'] if no else 0,'execution_counts':ex['counts'],
            'note_counts':no['counts'] if no else {},'distribution_ready':False}
    core.write_json(out/'post-apply-verification.json',result)
    return result

def cli(argv):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['preview','apply'])
    p.add_argument('--pptx',type=Path,required=True);p.add_argument('--claim-map',type=Path,required=True);p.add_argument('--new-evidence',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--audit',type=Path);p.add_argument('--approval',type=Path);p.add_argument('--preview-dir',type=Path)
    a=p.parse_args(argv)
    try:
        if a.action=='preview':
            if a.approval or a.preview_dir:raise ValueError('previewでは選択不要')
            print(prepare(a.pptx,a.claim_map,a.new_evidence,a.output,a.audit));return 0
        if not a.approval or not a.preview_dir:raise ValueError('比較画面の選択記録が必要')
        m=core.read_json(a.claim_map); plan=update.plan(update.open_deck(a.pptx,m),m,core.read_json(a.new_evidence))
        bound=binding(a.pptx,a.claim_map,a.new_evidence,plan)
        if core.read_json(a.preview_dir/'binding.json')!=bound or core.read_json(a.preview_dir/'plan.json')!=plan:raise ValueError('比較画面が古いか変更されています')
        ids=selection(core.read_json(a.approval),bound,[r['claim_id'] for r in plan['candidates'] if r['state']=='ready'])
        update.cli('update-apply',['--pptx',str(a.pptx),'--claim-map',str(a.claim_map),'--new-evidence',str(a.new_evidence),'--plan',str(a.preview_dir/'plan.json'),'--output',str(a.output),*[x for cid in ids for x in ('--claim-id',cid)]])
        target=a.output/(a.pptx.stem+'-updated.pptx')
        report=recheck(target,a.output/'claim-map.json',a.output)
        return 2 if report['execution_failures'] or report['note_conflicts'] else 0
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(1,f'比較・適用失敗: {e}\n')
