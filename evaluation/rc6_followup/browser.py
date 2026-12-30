"""Actual browser E2E for the documented OpenClaw retirement.
Public demo data only; optional private input never sent to CI.
"""
import argparse, json, subprocess, sys
from pathlib import Path
from pjt05 import core, modules, compare
ROOT=Path(__file__).resolve().parents[2]
CHANGE=Path(__file__).with_name('change.json')
CID='agents-10'
def revise(record,which):
    import copy
    r=copy.deepcopy(record);r.pop('integrity',None);r.pop('hybrid_policy',None);r.pop('grounded_policy',None)
    ch=core.read_json(CHANGE);fact=ch[which];sid='openclaw-dreaming-'+which
    r['sources'][sid]=dict(title='OpenClaw Memory',url=ch['url'],locator=ch['locator'],retrieved_at=ch['checked'],primary=True,notes=[fact['note']])
    i=next(i for i,c in enumerate(r['cards']) if c['id']==CID)
    c=r['cards'][i];c.update(title='OpenClawのメモリ管理',claim=fact['claim'],source_id=sid,exercise='インストールした版と公式文書を照合する。',check='Dreamingの利用条件を説明できるか。',learning_cue='安定版とベータ版の境界を混同せず、メモリ保存とDreaming機能を区別する。')
    d=r['generated_draft'];d['cards'][i]=dict(c,slide=i+3)
    check=core.check_card(d['cards'][i],r);check.update(status=core.STATUSES[0],reason='公式メモリ文書の版境界を確認した要点。',matched_note_index=1,method='operator-primary-release-check');d['checks'][i]=check
    d['model']='saved record with reviewed version-scoped change'
    core.seal(r);core.validate_record(r,r['topic']);core.draft_from_record(r);return r

def generate(record,root,template=None,visuals=None):
    r=root.with_suffix('.json');core.write_json(r,record)
    cmd=[sys.executable,'-m','pjt05',record['topic'],'--record',str(r),'--output',str(root),'--speaker-notes']
    cmd+=['--template',str(template)] if template else ['--public-demo']
    if template:cmd+=['--verify-execution']
    if visuals:cmd+=['--visual-catalog',str(visuals)]
    else:cmd+=['--no-visuals']
    subprocess.run(cmd,check=True,cwd=ROOT)
    return root/(record['topic']+'.pptx'),root/(record['topic']+'-claim-map.json')

def browser_check(preview,out,ids):
    from playwright.sync_api import sync_playwright
    out.mkdir(parents=True,exist_ok=True)
    errors=[]
    with sync_playwright() as pw:
        import os
        b=pw.chromium.launch(headless=True,executable_path=os.getenv('PJT05_CHROMIUM'),args=['--no-sandbox'])
        page=b.new_page(accept_downloads=True,viewport={'width':1280,'height':900})
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto((preview/'index.html').resolve().as_uri());page.locator('#save').wait_for()
        assert page.locator('#save').is_disabled()
        for cid in ids:
            box=page.locator(f'input[value="{cid}"]');assert box.count()==1
            box.check();assert box.is_checked()
        assert not page.locator('#save').is_disabled()
        assert page.locator('#count').inner_text()==f'{len(ids)}件選択'
        assert page.locator('article img').count()>=2
        assert page.locator('article img').first.evaluate('(e)=>e.complete && e.naturalWidth>0')
        page.screenshot(path=str(out/'desktop.png'),full_page=False)
        page.set_viewport_size({'width':390,'height':844})
        page.screenshot(path=str(out/'mobile.png'),full_page=False)
        with page.expect_download() as d:page.locator('#save').click()
        receipt=out/'module-selection.json';d.value.save_as(str(receipt))
        assert core.read_json(receipt)['selected']==ids
        for cid in ids:page.locator(f'input[value="{cid}"]').uncheck()
        assert page.locator('#save').is_disabled()
        assert not errors,errors
        result={'browser':b.version,'checked':ids,'download':True,'initial_disabled':True,'unchecked_disabled':True,'image_loaded':True,'javascript_errors':errors}
        core.write_json(out/'browser-result.json',result);b.close()
    return receipt

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--record',type=Path);p.add_argument('--template',type=Path);p.add_argument('--visuals',type=Path)
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    r=core.read_json(a.record or ROOT/'evidence/replay/agents-research.json')
    base,bmap=generate(revise(r,'old'),out/'historical',a.template,a.visuals)
    c,cm=generate(revise(r,'new'),out/'current',a.template,a.visuals)
    preview=out/'preview';rows=modules.preview(base,bmap,c,cm,preview)
    assert [x['id'] for x in rows]==[CID] and rows[0]['state']=='candidate',rows
    receipt=browser_check(preview,out/'browser',[CID])
    target=out/'updated.pptx';mapping,result=modules.apply(base,bmap,c,cm,core.read_json(receipt),target)
    core.write_json(out/'claim-map.json',mapping);core.write_json(out/'module-result.json',result)
    assert result['nonselected_parts_identical'] and not result['distribution_ready']
    assert mapping['claims'][CID]['claim']==core.read_json(CHANGE)['new']['claim']
    # compare target against the exact package parts of candidate; stale selection must fail.
    stale=core.read_json(receipt);stale['base']='0'*64
    try:modules.apply(base,bmap,c,cm,stale,out/'bad.pptx')
    except ValueError:pass
    else:raise AssertionError('stale selection permitted')
    compare.recheck(target,out/'claim-map.json',out)
    print(json.dumps({"browser":core.read_json(out/"browser/browser-result.json"),"module":result},ensure_ascii=False))
if __name__=='__main__':main()
