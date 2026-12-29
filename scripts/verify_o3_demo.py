"""Reproduce O-3 without external APIs, including an edited slide refusal."""
from argparse import ArgumentParser
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import subprocess
import sys

from pptx import Presentation

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pjt05.core import read_json, write_json
from pjt05.execution import catalog, _isolated_run


def main():
    parser=ArgumentParser()
    parser.add_argument('directory',type=Path)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--template',type=Path)
    group.add_argument('--public-demo',action='store_true')
    parser.add_argument('--render',action='store_true',help='LibreOfficeとPyMuPDFで全スライドを描画')
    args=parser.parse_args()
    directory=args.directory.resolve()
    if directory.exists() or directory.is_relative_to(ROOT):
        parser.error('リポジトリ外の存在しないディレクトリを指定してください')
    directory.mkdir(parents=True)
    output=directory/'examples'; baseline=directory/'baseline'
    opt=['--template',str(args.template.resolve())] if args.template else ['--public-demo']
    def run(*parts,expected=0):
        r=subprocess.run([sys.executable,'-m','pjt05',*map(str,parts)],cwd=ROOT,capture_output=True,text=True)
        if r.returncode!=expected:
            raise RuntimeError(f'終了コード {r.returncode}（期待 {expected}）: {r.stderr}')
        return r.stdout+r.stderr
    record={'mode':'saved-record replay; no new API calls','template':'course' if args.template else 'public-demo','topics':{}}
    for t,count in [('git',8),('agents',2)]:
        saved=ROOT/f'evidence/replay/{t}-research.json'
        for dest,extra in [(baseline,[]),(output,['--verify-execution'])]:
            log=run(t,'--record',saved,*opt,'--output',dest,*extra)
            (dest/f'{t}-generation.log').write_text(log)
        p=output/f'{t}.pptx';m=output/f'{t}-claim-map.json'
        before=baseline/f'{t}.pptx'
        a,b=read_json(m),read_json(baseline/f'{t}-claim-map.json')
        h=sha256(p.read_bytes()).hexdigest()
        report=read_json(output/f'{t}-execution-report.json')
        assert report['pptx_sha256']==h and report['counts']['passed']==count
        assert len(Presentation(p).slides)==len(Presentation(before).slides)==30
        assert len(a['claims'])==len(b['claims'])==27
        changed=[]
        for cid,c in a['claims'].items():
            old=b['claims'][cid]
            assert all(c[k]==old[k] for k in ('claim','evidence','verdict','slide_title'))
            assert c['pptx'].get('visual')==old['pptx'].get('visual')
            if 'execution' in c['pptx']: changed.append(c['pptx']['slide_number'])
        with ZipFile(p) as x,ZipFile(before) as y:
            assert [i for i in range(1,31) if x.read(f'ppt/slides/slide{i}.xml')!=y.read(f'ppt/slides/slide{i}.xml')]==changed
        for suffix in ('factcheck','sources','research','visual-report'):
            assert read_json(output/f'{t}-{suffix}.json')==read_json(baseline/f'{t}-{suffix}.json')
        rerun=directory/f'{t}-recheck'
        run('verify-execution','--pptx',p,'--claim-map',m,'--output',rerun)
        assert read_json(rerun/'execution-report.json')['counts']==report['counts']
        assert sha256(p.read_bytes()).hexdigest()==h
        record['topics'][t]={'slides':30,'claims_unchanged':27,'visuals_unchanged':4,
                             'changed_slides':changed,'unchanged_slide_xml':30-count,
                             'passed':count,'not_applicable':27-count,'api_calls':0,'pptx_unchanged_after_recheck':True,
                             'generation_seconds':read_json(output/f'{t}-run.json')['seconds']}
    # Negative slide: the text AND mapping hash are edited. Still refuses since built-in code differs.
    p=output/'git.pptx';m=read_json(output/'git-claim-map.json');deck=Presentation(p)
    cid='git-11';meta=m['claims'][cid]['pptx']['execution']
    slide=deck.slides[12];shape=next(s for s in slide.shapes if s.name==meta['shape_name'])
    shape.text='git switch main';meta['code']=shape.text;meta['text_sha256']=sha256(shape.text.encode()).hexdigest()
    negative=directory/'negative';negative.mkdir()
    deck.save(negative/'edited.pptx');write_json(negative/'edited-map.json',m)
    run('verify-execution','--pptx',negative/'edited.pptx','--claim-map',negative/'edited-map.json',
        '--output',negative/'result',expected=2)
    bad=read_json(negative/'result/execution-report.json')
    row=next(r for r in bad['rows'] if r['claim_id']==cid)
    assert row['state']=='blocked' and not row['steps']
    # Safe, bundled test-only controls execute in the same isolation (never user-supplied).
    controls={}
    for label,command in [('wrong_behavior','git switch main'),('bad_option','git switch --not-a-real-option')]:
        spec=dict(catalog()[cid],code=command)
        r=_isolated_run(cid,spec)
        assert r['state']=='failed'
        controls[label]=r
    assert controls['wrong_behavior']['steps'][0]['exit_code']==0
    assert controls['bad_option']['steps'][0]['exit_code']!=0
    write_json(negative/'trusted-controls.json',controls)
    record['negative']={'edited_deck_and_forged_hash':'blocked; zero execution of edited example',
                        'successful_exit_wrong_behavior':'failed','invalid_option':'failed'}
    if args.render:
        import fitz
        for label,dest in [('examples',output),('baseline',baseline)]:
            render=dest/'render';render.mkdir()
            logs=subprocess.run(['soffice','-env:UserInstallation=file://'+str(directory/('lo-'+label)),
                                 '--headless','--convert-to','pdf','--outdir',str(render),
                                 str(dest/'git.pptx'),str(dest/'agents.pptx')],check=True,capture_output=True,text=True)
            (render/'render.log').write_text(logs.stdout+logs.stderr)
        for t,v in record['topics'].items():
            with fitz.open(output/f'render/{t}.pdf') as pdf, fitz.open(baseline/f'render/{t}.pdf') as old:
                assert len(pdf)==len(old)==30
                pixel_diffs=[]
                for i in range(1,31):
                    if i in v['changed_slides']:
                        pdf[i-1].get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(output/f'render/{t}-{i}.png')
                    else:
                        assert pdf[i-1].get_text()==old[i-1].get_text()
                        if pdf[i-1].get_pixmap().samples!=old[i-1].get_pixmap().samples:
                            pixel_diffs.append(i)
                            for deck,dest in [(pdf,output),(old,baseline)]:
                                deck[i-1].get_pixmap().save(dest/f'render/{t}-regression-{i}.png')
                v['rendered_pages']=len(pdf)
                v['non_target_pdf_text_equal']=True
                v['non_target_pixel_diff_pages']=pixel_diffs
                v['non_target_pixel_exact']=30-len(v['changed_slides'])-len(pixel_diffs)
    write_json(directory/'verification.json',record)
    print(record)


if __name__=='__main__':
    main()
