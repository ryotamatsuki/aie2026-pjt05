"""O-6: generate a public, offline, captioned demonstration from real runs.

No course template, private folder, arbitrary input deck, credentials or web page
is read. Images are rendered from freshly generated public-demo PPTX and a
local HTML result. The video is an edited operation record, not a live capture.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pjt05.core import seal, verify_record, check_card, plan_cards, read_json, write_json
from pjt05.notes import body
from pptx import Presentation

def run(args, log, expect=0):
    result = subprocess.run([str(x) for x in args], cwd=ROOT, capture_output=True, text=True)
    log.write_text(result.stdout + result.stderr, encoding='utf-8')
    if result.returncode != expect:
        raise RuntimeError(f'Command failed: {args[0]} ({result.returncode}) — see {log}')
    return result


def year_fixture(dest):
    """A deliberately wrong *metadata* year, not a fictitious Git fact.

    The correct value is derived from the existing saved source timestamp.
    No original evidence or general-purpose date matcher is modified.
    """
    dest.mkdir()
    r = read_json(ROOT/'evidence/replay/git-research.json')
    verify_record(r)
    if 'integrity' not in r:
        raise ValueError('未検証の記録からデモ用判定を作成できません')
    source = deepcopy(r['sources']['book'])
    actual = source['retrieved_at'][:4]
    wrong = str(int(actual)-1)
    prefix, suffix = 'Git公式チュートリアルの保存調査記録の取得年は', '年である。'
    old, new = prefix+wrong+suffix, prefix+actual+suffix
    source.update(locator='保存調査記録の取得日時（検証用メタデータ）',
                  notes=[new], contradicts=[old])
    r['sources']['o6-year-fixture'] = source
    i = next(i for i,c in enumerate(r['cards']) if c['id']=='git-03')
    for card in (r['cards'][i],r['generated_draft']['cards'][i]):
        card.update(claim=old,source_id='o6-year-fixture',
                    title='取得年の誤記検出（検証用）')
    check = check_card(dict(r['generated_draft']['cards'][i],slide=i+3),r)
    assert check['status']=='支持されない', check
    r['generated_draft']['checks'][i]=check
    seal(r)
    write_json(dest/'record.json',r)
    write_json(dest/'new-evidence.json',{'schema_version':1,'topic':'git',
               'claims':{'git-03':{'claim':new,'evidence':dict(source,source_id='o6-year-fixture'),
                                   'fact_slot':{'prefix':prefix,'suffix':suffix,'value':actual}}}})
    return old,new,source['retrieved_at']


def warning_probe():
    """Repeat the existing fixed error/paraphrase evaluation on public records."""
    cases=runpy.run_path(str(ROOT/'tests/evaluate.py'))
    scores={}
    for t in ('git','agents'):
        record=read_json(ROOT/f'evidence/replay/{t}-research.json')
        cards=plan_cards(record)
        def flagged(group):
            return sum(check_card(dict(cards[i-1],claim=claim),record)['status']!='支持される'
                       for i,claim in group.items())
        bad=cases['NEGATIVE'][t];good=cases['PARAPHRASES'][t]
        scores[t]={'injected_errors':len(bad),'warnings_without_check':0,
                   'warnings_with_check':flagged(bad),'correct_paraphrases':len(good),
                   'correct_paraphrases_flagged':flagged(good)}
    return scores


def collect(d):
    # Fresh public-only generation. Never accept arbitrary pre-existing artifacts.
    start=time.monotonic()
    o5=d/'o5'; o1=d/'o1'; year=d/'year'
    run([sys.executable,'scripts/verify_o5_demo.py',o5,'--public-demo'],d/'o5.log')
    run([sys.executable,'scripts/verify_o1_demo.py',o1,'--public-demo'],d/'o1.log')
    old,new,stamp=year_fixture(year)
    before=year/'before';after=year/'after'
    run([sys.executable,'-m','pjt05','git','--record',year/'record.json','--public-demo',
         '--no-visuals','--output',before],year/'generate.log')
    common=['--pptx',before/'git.pptx','--claim-map',before/'git-claim-map.json',
            '--new-evidence',year/'new-evidence.json']
    run([sys.executable,'-m','pjt05','update-plan',*common,'--output',year/'plan.json'],year/'plan.log')
    p=read_json(year/'plan.json')['candidates'][0]
    assert p['state']=='ready' and p['before']['claim']==old and p['after']['claim']==new
    run([sys.executable,'-m','pjt05','update-apply',*common,'--plan',year/'plan.json',
         '--claim-id','git-03','--output',after],year/'apply.log')
    from zipfile import ZipFile
    with ZipFile(before/'git.pptx') as a,ZipFile(after/'git-updated.pptx') as b:
        diff=[n for n in a.namelist() if a.read(n)!=b.read(n)]
        assert set(diff)<= {'ppt/slides/slide5.xml','ppt/slides/_rels/slide5.xml.rels'}
        assert 'ppt/slides/slide5.xml' in diff
    assert old in [s.text for s in Presentation(before/'git.pptx').slides[4].shapes if s.has_text_frame]
    assert new in [s.text for s in Presentation(after/'git-updated.pptx').slides[4].shapes if s.has_text_frame]
    results={'mode':'public-demo / saved-record replay','topics':{},'year_fixture':{
        'old':old,'new':new,'retrieved_at':stamp,'candidate':p['state'],
        'before_status':p['before']['verdict']['status'],'after_status':p['after']['verdict']['status'],
        'changed_package_parts':diff,'other_slides_unchanged':29,'synthetic_metadata_test':True},
        'o1':read_json(o1/'verification.json'),'warning_probe':warning_probe(),
        'seconds':round(time.monotonic()-start,2)}
    for t in ('git','agents'):
        ja=o5/'japanese'
        fact=read_json(ja/f'{t}-factcheck.json')['claims']
        counts=Counter(c['status'] for c in fact)
        ex=read_json(ja/f'{t}-execution-report.json')
        notes=read_json(ja/f'{t}-notes-report.json')
        ver=read_json(o5/f'verify-{t}/english-verification.json')
        generation=read_json(ja/f'{t}-run.json')
        assert generation['template']=='public-demo' and generation['api_calls']==0
        assert ver['passed'] and notes['counts']=={'matched':30,'conflict':0}
        assert len(fact)==27 and all(c['url'] for c in fact)
        results['topics'][t]={'slides':generation['slides'],'claims':len(fact),
            'sources_linked':sum(bool(c['url']) for c in fact),
            'verdicts':{s:counts[s] for s in ('支持される','支持されない','確認できない')},
            'visuals':generation['visuals_generated'],'execution_passed':ex['counts']['passed'],
            'notes':notes['counts']['matched'],'english_verified':ver['passed'],
            'api_calls':generation['api_calls'],'generation_seconds':generation['seconds']}
    write_json(d/'results.json',results)
    return results


def convert(d):
    pdf=d/'pdf';pdf.mkdir()
    sources=[d/'o5/japanese/git.pptx',d/'o5/japanese/agents.pptx',
             d/'o5/git/git-en.pptx',d/'o5/agents/agents-en.pptx',
             d/'year/after/git-updated.pptx']
    run(['soffice','-env:UserInstallation=file://'+str(d/'lo'),
         '--headless','--convert-to','pdf','--outdir',pdf,*sources],d/'render.log')
    # Before files with colliding basename, and the ordinary O-1 example.
    for label,src in [('year-before',d/'year/before/git.pptx'),
                      ('command-before',d/'o1/before/git.pptx'),
                      ('command-after',d/'o1/after/git-updated.pptx')]:
        dest=pdf/label;dest.mkdir()
        run(['soffice','-env:UserInstallation=file://'+str(d/'lo'),
             '--headless','--convert-to','pdf','--outdir',dest,src],d/f'{label}-render.log')
    import fitz
    for p in pdf.rglob('*.pdf'):
        with fitz.open(p) as doc:
            assert len(doc)==30,p
    return pdf


def capture_report(d):
    """Extract the actual report's matching anchor and article, with an optional
    real Chromium screenshot when a working browser is installed.
    """
    from lxml import html
    path=d/'year/before/git-review.html'
    doc=html.parse(str(path))
    link=doc.xpath('//*[@id="needs-review"]//a[@href="#slide-5"]')
    article=doc.xpath('//*[@id="slide-5"]')
    assert len(link)==len(article)==1
    assert '支持されない' in article[0].text_content() and '取得年' in article[0].text_content()
    line=lambda x:' '.join(x.text_content().split())
    pairs={line(term):line(value) for term,value in
           zip(article[0].xpath('.//dt'),article[0].xpath('.//dd'))}
    extract={'anchor':link[0].get('href'),'link_text':line(link[0]),
             'heading':line(article[0].xpath('.//h3')[0]),
             'status':line(article[0].xpath('.//*[contains(@class,"badge")]')[0]),
             'fields':pairs,'capture':'HTML DOM extract'}
    # Optional browser, no network allowed. The normal rendering uses actual
    # DOM data and clearly labels it as a text extract if no binary exists.
    browser_path=os.environ.get('PJT05_VIDEO_CHROMIUM')
    if browser_path:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=browser_path,headless=True,
                                      args=['--no-sandbox','--disable-dev-shm-usage'])
            page=browser.new_page(viewport={'width':1170,'height':825},device_scale_factor=1)
            page.route(re.compile(r'^https?://'),lambda route:route.abort())
            page.goto(path.as_uri())
            anchor=page.locator('#needs-review a[href="#slide-5"]')
            anchor.click()
            assert page.evaluate('location.hash')=='#slide-5'
            page.locator('#slide-5').screenshot(path=str(d/'report-detail.png'))
            browser.close()
        extract['capture']='Chromium screenshot'
    write_json(d/'report-extract.json',extract)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path,help='new output directory outside the repository')
    p.add_argument('--collect-only',action='store_true',help='run and verify public fixtures without video tools')
    a=p.parse_args()
    d=a.directory.resolve()
    if d.exists() or d.is_relative_to(ROOT):
        p.error('Use a new output directory outside the repository')
    d.mkdir(parents=True)
    results=collect(d)
    if not a.collect_only:
        run([sys.executable,'scripts/verify_r1_demo.py','--clean',d/'o5/japanese',
             '--output',d/'layout'],d/'layout.log')
        results['layout']=read_json(d/'layout/verification.json')
        comparison=read_json(ROOT/'evaluation/hybrid/live/live-summary.json')
        results['hybrid_comparison']={
            'holdout':comparison['n_holdout'],'lecture':comparison['n_lecture'],
            'single_correct':comparison['results']['single']['correct'],
            'hybrid_correct':comparison['results']['hybrid']['correct'],
            'hybrid_false_support':comparison['results']['hybrid']['false_support'],
            'anchors':comparison['anchors']['hybrid'],
        }
        write_json(d/'results.json',results)
        convert(d)
        capture_report(d)
        from scripts.o6_video import render_video
        render_video(d,results)
    print(json.dumps(results['topics'],ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
