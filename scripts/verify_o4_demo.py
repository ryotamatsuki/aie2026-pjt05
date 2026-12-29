"""O-4 end-to-end demo: full O-3 + O-4, native notes, and negative/partial update tests."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import subprocess
import sys
import re
import unicodedata

from pptx import Presentation

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pjt05.core import read_json, write_json
from pjt05.notes import body
from scripts.prepare_o1_demo import CID, OLD, NEW, prepare


def compare_package(before,after):
    """Compare slide and chart XML. Workbook creation timestamps may differ."""
    compared=0
    workbooks=0
    with ZipFile(before) as old, ZipFile(after) as new:
        for name in old.namelist():
            if name.startswith(('ppt/slides/','ppt/charts/','ppt/slideLayouts/','ppt/slideMasters/','ppt/embeddings/')):
                if name.startswith('ppt/slides/_rels/'):
                    # A native notesSlide relationship is expected in the O-4 version.
                    continue
                if name.startswith('ppt/embeddings/') and name.endswith('.xlsx'):
                    with ZipFile(BytesIO(old.read(name))) as a, ZipFile(BytesIO(new.read(name))) as b:
                        assert set(a.namelist())==set(b.namelist())
                        assert all(a.read(n)==b.read(n) for n in a.namelist() if n!='docProps/core.xml')
                        workbooks+=1
                else:
                    assert old.read(name)==new.read(name), name
                    compared+=1
    return {'unchanged_slide_chart_layout_master_parts':compared,'embedded_workbooks_data_equal':workbooks}


def main():
    parser=ArgumentParser()
    parser.add_argument('directory',type=Path)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--template',type=Path)
    group.add_argument('--public-demo',action='store_true')
    parser.add_argument('--render',action='store_true',help='LibreOfficeで通常スライド・ノートページPDFを生成')
    args=parser.parse_args()
    d=args.directory.resolve()
    if d.exists() or d.is_relative_to(ROOT):
        parser.error('リポジトリ外の存在しないディレクトリを指定してください')
    d.mkdir(parents=True)
    baseline,output=d/'baseline',d/'notes'
    opt=['--template',str(args.template.resolve())] if args.template else ['--public-demo']
    def run(*parts,expected=0):
        r=subprocess.run([sys.executable,'-m','pjt05',*map(str,parts)],cwd=ROOT,capture_output=True,text=True)
        if r.returncode!=expected:
            raise RuntimeError(f'終了コード {r.returncode}（期待 {expected}）: {r.stdout} {r.stderr}')
        return r.stdout+r.stderr
    report={'mode':'saved-record replay; no new API calls','template':'course' if args.template else 'public-demo','topics':{}}
    for t,count in [('git',8),('agents',2)]:
        saved=ROOT/f'evidence/replay/{t}-research.json'
        # Both comparable versions include and actually run the O-3 examples.
        for dest,extra in [(baseline,[]),(output,['--speaker-notes'])]:
            log=run(t,'--record',saved,*opt,'--verify-execution','--output',dest,*extra)
            (dest/f'{t}-generation.log').write_text(log)
        p=output/f'{t}.pptx'; m=read_json(output/f'{t}-claim-map.json')
        old=read_json(baseline/f'{t}-claim-map.json')
        assert m['claims']==old['claims']
        for suffix in ('sources','factcheck','research','visual-report'):
            assert read_json(output/f'{t}-{suffix}.json')==read_json(baseline/f'{t}-{suffix}.json')
        checks=read_json(output/f'{t}-notes-report.json')
        h=sha256(p.read_bytes()).hexdigest()
        assert checks['counts']=={'matched':30,'conflict':0} and checks['pptx_sha256']==h
        recheck=d/f'{t}-recheck'
        run('verify-notes','--pptx',p,'--claim-map',output/f'{t}-claim-map.json','--output',recheck)
        assert read_json(recheck/'notes-report.json')['counts']==checks['counts']
        assert sha256(p.read_bytes()).hexdigest()==h
        deck=Presentation(p)
        assert len(deck.slides)==30
        note_text=[]
        warnings=0
        refs=0
        for n,slide in enumerate(deck.slides,1):
            row=m['speaker_notes']['slides'][str(n)]
            f=body(slide)
            assert len(row['sources'])>=1
            refs+=len(row['sources'])
            if row['claim_id'] and row['verdict']['status']!='支持される':
                assert '元資料を確認するまでは事実として断定しない' in f.text
                warnings+=1
            note_text.append(f'## {n}. {row["slide_title"]}\n\n'+f.text+'\n')
        (output/f'{t}-notes-readback.md').write_text('# PPTXから読み直した講師ノート\n\n'+'\n'.join(note_text))
        for dest in (baseline,output):
            assert read_json(dest/f'{t}-execution-report.json')['counts']['passed']==count
        report['topics'][t]={'slides':30,'notes_matched':30,'source_entries':refs,
                            'claims_unchanged':27,'warnings_preserved_in_notes':warnings,
                            'visuals_unchanged':4,'execution_passed':count,'api_calls':0,
                            'unchanged_slide_xml':30,'original_unchanged_after_recheck':True,
                            'generation_seconds':read_json(output/f'{t}-run.json')['seconds'],
                            **compare_package(baseline/f'{t}.pptx',p)}
    # Negative: lecturer edits only the note. No text on the visible slide is changed.
    neg=d/'negative';neg.mkdir()
    p=output/'git.pptx'; deck=Presentation(p)
    body(deck.slides[4]).paragraphs[1].runs[0].text='講師によるノート編集（検証用）'
    changed=neg/'edited.pptx';deck.save(changed)
    h=sha256(changed.read_bytes()).hexdigest()
    run('verify-notes','--pptx',changed,'--claim-map',output/'git-claim-map.json','--output',neg/'review',expected=2)
    r=read_json(neg/'review/notes-report.json')
    assert r['counts']=={'matched':29,'conflict':1} and r['rows'][4]['state']=='conflict'
    assert sha256(changed.read_bytes()).hexdigest()==h
    # O-1 with O-4, without O-3 code on the intentionally erroneous target.
    upd=d/'partial-update';upd.mkdir();prepare(upd/'input')
    run('git','--record',upd/'input/old-research.json',*opt,'--speaker-notes','--output',upd/'before')
    target=upd/'before/git.pptx'; deck=Presentation(target)
    body(deck.slides[8]).paragraphs[1].runs[0].text='別ページに講師が手修正したノート（検証用）'
    deck.save(target);h=sha256(target.read_bytes()).hexdigest()
    common=['--pptx',target,'--claim-map',upd/'before/git-claim-map.json','--new-evidence',upd/'input/new-evidence.json']
    run('update-plan',*common,'--output',upd/'plan.json')
    run('update-apply',*common,'--plan',upd/'plan.json','--claim-id',CID,'--output',upd/'after')
    new=upd/'after/git-updated.pptx'
    assert sha256(target.read_bytes()).hexdigest()==h
    updated=Presentation(new)
    assert NEW in body(updated.slides[4]).text and OLD not in body(updated.slides[4]).text
    assert '別ページに講師が手修正したノート' in body(updated.slides[8]).text
    with ZipFile(target) as a, ZipFile(new) as b:
        assert set(a.namelist())==set(b.namelist())
        diff=sorted(n for n in a.namelist() if a.read(n)!=b.read(n))
        assert set(diff)=={'ppt/slides/slide5.xml','ppt/slides/_rels/slide5.xml.rels',
                           'ppt/notesSlides/notesSlide5.xml','ppt/notesSlides/_rels/notesSlide5.xml.rels'}
    run('verify-notes','--pptx',new,'--claim-map',upd/'after/claim-map.json','--output',upd/'recheck',expected=2)
    assert read_json(upd/'recheck/notes-report.json')['counts']=={'matched':29,'conflict':1}
    # Changing the target note after approval blocks O-1 rather than overwriting lecturer text.
    deck=Presentation(target);body(deck.slides[4]).paragraphs[1].runs[0].text='対象ノートを手修正（検証用）'
    edited_target=upd/'edited-target.pptx'; deck.save(edited_target); h=sha256(edited_target.read_bytes()).hexdigest()
    edited_common=['--pptx',edited_target,*common[2:]]
    run('update-apply',*edited_common,'--plan',upd/'plan.json','--claim-id',CID,'--output',upd/'blocked',expected=1)
    assert sha256(edited_target.read_bytes()).hexdigest()==h and not (upd/'blocked').exists()
    report['negative']={'edited_note':'conflict, input unchanged, 29 other notes matched',
                        'o1_target_note_edit':'blocked, no output'}
    report['partial_update']={'claim_id':CID,'before':OLD,'after':NEW,
                              'changed_package_parts':diff,'other_lecturer_note_preserved':True,
                              'original_unchanged':True}
    if args.render:
        import fitz
        def render(src,dest,label,notes=False):
            dest.mkdir()
            filter='pdf:impress_pdf_Export'
            if notes:
                filter+=':{"ExportNotesPages":{"type":"boolean","value":"true"},"ExportOnlyNotesPages":{"type":"boolean","value":"true"}}'
            log=subprocess.run(['soffice','-env:UserInstallation=file://'+str(d/('lo-'+label)),
                                '--headless','--convert-to',filter,'--outdir',str(dest),
                                str(src/'git.pptx'),str(src/'agents.pptx')],check=True,capture_output=True,text=True)
            (dest/'render.log').write_text(log.stdout+log.stderr)
        render(output,output/'render','notes-regular')
        render(baseline,baseline/'render','baseline')
        render(output,output/'notes-pages','notes-print',notes=True)
        for t,v in report['topics'].items():
            with fitz.open(output/f'render/{t}.pdf') as pdf, fitz.open(baseline/f'render/{t}.pdf') as old:
                assert len(pdf)==len(old)==30
                unequal=[]
                for i,(a,b) in enumerate(zip(pdf,old),1):
                    assert a.get_text()==b.get_text(),(t,i)
                    if a.get_pixmap().samples!=b.get_pixmap().samples: unequal.append(i)
                v['regular_pdf_text_equal']=30
                v['regular_pdf_exact_pixels']=30-len(unequal)
                v['regular_pdf_pixel_diff_pages']=unequal
            with fitz.open(output/f'notes-pages/{t}.pdf') as pdf:
                assert len(pdf)==30
                rows=read_json(output/f'{t}-claim-map.json')['speaker_notes']['slides']
                def normalize(text):
                    return re.sub(r'\s+','',unicodedata.normalize('NFKC',text))
                for n,page in enumerate(pdf,1):
                    text=normalize(page.get_text())
                    assert '話す要点' in text and '出典' in text
                    for entry in rows[str(n)]['paragraphs']:
                        assert normalize(entry['text']) in text,(t,n,entry['kind'])
                for page_num in (1,2,5,13,22,30):
                    pdf[page_num-1].get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(output/f'notes-pages/{t}-{page_num}.png')
                v['notes_print_pages']=30
                v['all_notes_paragraphs_in_pdf']=True
    write_json(d/'verification.json',report)
    print(report)


if __name__=='__main__':
    main()
