"""Explicit whole-slide update, with byte-preserving unrelated parts.
A candidate is not evidence of a real-world change. Operator selection is
required and never authorizes distribution. Shared resource changes are refused.
"""
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import posixpath
from . import core, update, compare

def parts_for(slide):
    parts=set()
    for p in [slide.part, *([slide.notes_slide.part] if slide.has_notes_slide else [])]:
        n=str(p.partname).lstrip('/')
        folder,name=posixpath.split(n)
        parts.update([n,folder+'/_rels/'+name+'.rels'])
    return parts

def relationships(name, data):
    if not name.endswith('.rels'): return []
    parent=posixpath.dirname(posixpath.dirname(name))
    result=[]
    for rel in ET.fromstring(data):
        if rel.get('TargetMode')=='External': continue
        target=rel.get('Target','')
        result.append(target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join(parent,target)))
    return result

def plan(base, bm, candidate, cm):
    b=update.open_deck(base,bm); c=update.open_deck(candidate,cm)
    if bm['topic']!=cm['topic'] or set(bm['claims'])!=set(cm['claims']) or len(b.slides)!=len(c.slides):
        raise ValueError('題材・ID・枚数不一致')
    result=[]
    with ZipFile(base) as bz, ZipFile(candidate) as cz:
        for cid,old in bm['claims'].items():
            new=cm['claims'][cid]
            n=old['pptx']['slide_number']
            if n!=new['pptx']['slide_number']:raise ValueError('スライド位置不一致')
            # Ignore deck identity and formatting-only regeneration.
            fields=('claim','slide_title','evidence','verdict')
            if all(old[k]==new[k] for k in fields):continue
            state='candidate'; reason='本文・出典・判定の差。教育改善、根拠更新、技術変更は別途判別。'
            pp=[]
            try:
                bs,_=update.locate(b,old,cid); cs,_=update.locate(c,new,cid)
                update.check_generated_note(b,bm,old);update.check_generated_note(c,cm,new)
                bp=parts_for(bs);cp=parts_for(cs)
                if bp!=cp or bs.slide_id!=cs.slide_id:raise ValueError('モジュール位置不一致')
                from .baseline import check
                check(bz,bm,n,bp);check(cz,cm,n,cp)
                pp=sorted(cp)
                if not set(pp)<=set(bz.namelist()) or not set(pp)<=set(cz.namelist()):raise ValueError('パッケージ部品追加不可')
                for part in pp:
                    for ref in relationships(part,cz.read(part)):
                        if ref not in cp and (ref not in bz.namelist() or ref not in cz.namelist() or bz.read(ref)!=cz.read(ref)):
                            raise ValueError('共有部品の差分あり。単独適用不可')
                if (old.get('pptx',{}).get('visual') or {}).get('kind')=='chart' or (new.get('pptx',{}).get('visual') or {}).get('kind')=='chart':
                    raise ValueError('グラフ共有部品は個別適用対象外')
            except (ValueError,KeyError) as e:state='review';reason=str(e)
            result.append(dict(id=cid,slide=n,state=state,reason=reason,parts=pp))
    return result

def binding(base,bmap,candidate,cmap,rows):
    return dict(schema_version=1,base=compare.digest(base),base_map=compare.digest(bmap),candidate=compare.digest(candidate),candidate_map=compare.digest(cmap),plan=compare.plan_digest(rows))

def apply(base,bmap,candidate,cmap,receipt,target):
    bm=core.read_json(bmap);cm=core.read_json(cmap);rows=plan(base,bm,candidate,cm)
    bound=binding(base,bmap,candidate,cmap,rows)
    ids=compare.selection(receipt,bound,[r['id'] for r in rows if r['state']=='candidate'])
    output=deepcopy(bm); parts={}
    with ZipFile(candidate) as cz:
        for row in rows:
            if row['id'] not in ids:continue
            cid=row['id'];n=str(row['slide'])
            for part in row['parts']:parts[part]=cz.read(part)
            output['generated_baseline'][n]=deepcopy(cm['generated_baseline'][n])
            output['claims'][cid]=deepcopy(cm['claims'][cid])
            if 'speaker_notes' in output:output['speaker_notes']['slides'][n]=deepcopy(cm['speaker_notes']['slides'][n])
    if Path(target).exists():raise ValueError('新規出力を指定')
    update.patch_archive(base,target,parts)
    opened=update.open_deck(target,output)
    for cid in ids:
        update.locate(opened,output['claims'][cid],cid);update.check_generated_note(opened,output,output['claims'][cid])
    with ZipFile(base) as bz,ZipFile(target) as tz:
        modified=[n for n in bz.namelist() if bz.read(n)!=tz.read(n)]
    if not set(modified)<=set(parts):raise ValueError('対象外部品の差分')
    return output,dict(selected=ids,modified_parts=modified,nonselected_parts_identical=True,distribution_ready=False)

def preview(base,bmap,candidate,cmap,out):
    """Render actual PPTX pages locally and export a bound selection."""
    import html,json
    from . import layout
    out=compare.safe_out(Path(out));out.mkdir(parents=True)
    bm=core.read_json(bmap);cm=core.read_json(cmap)
    rows=plan(base,bm,candidate,cm);bound=binding(base,bmap,candidate,cmap,rows)
    core.write_json(out/'plan.json',rows);core.write_json(out/'binding.json',bound)
    before=layout.render(base,out/'before');after=layout.render(candidate,out/'after')
    es=lambda s:html.escape(str(s),quote=True)
    body=[]
    for r in rows:
        n=r['slide'];cid=r['id'];old=bm['claims'][cid];new=cm['claims'][cid]
        mark=f'<label><input type="checkbox" value="{es(cid)}"> 選択して更新候補に適用</label>' if r['state']=='candidate' else ''
        body.append(f'<article><h2>{n}｜{es(new["slide_title"])}｜{es(r["state"])}</h2><div class="pair"><figure><figcaption>変更前</figcaption><img src="before/slide-{n:02d}.png" alt="変更前"></figure><figure><figcaption>更新候補</figcaption><img src="after/slide-{n:02d}.png" alt="変更候補"></figure></div><p>旧：{es(old["claim"])}</p><p>新：{es(new["claim"])}</p><p>判定：{es(new["verdict"]["status"])}／{es(new["verdict"]["reason"])}</p><p>出典：{es(new["evidence"]["url"])} ／ {es(new["evidence"]["locator"])}</p><p>{es(r["reason"])}</p>{mark}</article>')
    token=json.dumps(bound,ensure_ascii=True).replace('<','\\u003c')
    (out/'index.html').write_text(f'''<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>変更候補の確認</title><style>body{{background:#f1f5f6;color:#183a43;font:16px/1.6 system-ui;margin:0}}main{{max-width:1100px;margin:auto;padding:24px}}article{{background:white;padding:20px;margin:20px 0;border-radius:12px}}.pair{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}figure{{margin:0}}img{{width:100%}}button{{background:#116e70;color:white;padding:12px;border:0;border-radius:6px}}button:disabled{{opacity:.4}}label{{display:block;background:#d8eeee;padding:12px}}nav{{position:sticky;top:0;background:white;padding:12px}}</style><main><h1>変更候補の比較・選択</h1><p>本文・根拠・判定に差がある候補のみ表示。選択は変更処理用であり配布承認ではありません。</p><nav>{len(rows)}件の変更候補 <span id="count">0件選択</span> <button id="save" disabled>選択記録を保存</button></nav>{''.join(body)}</main><script>const binding={token};const boxes=[...document.querySelectorAll('input[type=checkbox]')];const btn=document.getElementById('save');const selected=()=>boxes.filter(x=>x.checked).map(x=>x.value);boxes.forEach(x=>x.addEventListener('change',()=>{{document.getElementById('count').textContent=selected().length+'件選択';btn.disabled=!selected().length}}));btn.addEventListener('click',()=>{{if(!selected().length)return;const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({{...binding,selected:selected()}},null,2)],{{type:'application/json'}}));a.download='module-selection.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}});</script></html>''',encoding='utf-8')
    return rows

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['preview','apply'])
    for k in ('base','base-map','candidate','candidate-map','output'):p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--receipt',type=Path)
    a=p.parse_args()
    if a.action=='preview':preview(a.base,a.base_map,a.candidate,a.candidate_map,a.output)
    else:
        if not a.receipt:p.error('receipt required')
        out=compare.safe_out(a.output);out.mkdir(parents=True)
        m,result=apply(a.base,a.base_map,a.candidate,a.candidate_map,core.read_json(a.receipt),out/'updated.pptx')
        core.write_json(out/'claim-map.json',m);core.write_json(out/'module-result.json',result)
        compare.recheck(out/'updated.pptx',out/'claim-map.json',out)
if __name__=='__main__':main()
