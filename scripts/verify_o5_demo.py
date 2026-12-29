"""Reproducible O-5 demo with two native decks, verification and negative cases."""
from argparse import ArgumentParser
from pathlib import Path
import re
import sys
import subprocess
import unicodedata

from pptx import Presentation

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pjt05.core import read_json,write_json
from pjt05.english import sha,JP
from pjt05.notes import body


def display(pptx, regular, notes, rows):
    import fitz
    def norm(t):
        return re.sub(r'\s+','',unicodedata.normalize('NFKC',t))
    deck=Presentation(pptx)
    boxes=paragraphs=chart_labels=0
    with fitz.open(regular) as pdf,fitz.open(notes) as npdf:
        assert len(pdf)==len(npdf)==len(deck.slides)==30
        for n,(s,p,notes_page,row) in enumerate(zip(deck.slides,pdf,npdf,rows),1):
            text=norm(p.get_text())
            assert not JP.search(text),(n,'Japanese generated text')
            a=p.rect.width/deck.slide_width;b=p.rect.height/deck.slide_height
            for shape in s.shapes:
                if shape.has_text_frame and shape.text:
                    rect=fitz.Rect(shape.left*a-3,shape.top*b-3,(shape.left+shape.width)*a+3,(shape.top+shape.height)*b+3)
                    assert norm(shape.text) in norm(p.get_textbox(rect)),(n,shape.name,shape.text)
                    boxes+=1
                elif shape.has_table:
                    for cell in shape.table.iter_cells():
                        assert norm(cell.text) in text,(n,cell.text)
                        boxes+=1
                elif shape.has_chart:
                    for v in shape.chart._element.xpath('.//c:strCache/c:pt/c:v'):
                        assert norm(v.text) in text,(n,v.text)
                        chart_labels+=1
            for para in row['notes_en']:
                if para:
                    assert norm(para) in norm(notes_page.get_text()),(n,para)
                    paragraphs+=1
    return {'slides_rendered':30,'notes_pages_rendered':30,'text_boxes_and_table_cells_readback':boxes,
            'chart_labels_readback':chart_labels,'note_paragraphs_readback':paragraphs}


def main():
    p=ArgumentParser()
    p.add_argument('directory',type=Path)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--template',type=Path);g.add_argument('--public-demo',action='store_true')
    p.add_argument('--render',action='store_true')
    a=p.parse_args();d=a.directory.resolve()
    if d.exists() or d.is_relative_to(ROOT):p.error('Use a new directory outside repository')
    d.mkdir(parents=True)
    ja=d/'japanese'
    option=['--template',a.template.resolve()] if a.template else ['--public-demo']
    def run(*args,code=0):
        r=subprocess.run([sys.executable,'-m','pjt05',*map(str,args)],cwd=ROOT,capture_output=True,text=True)
        assert r.returncode==code,(r.returncode,r.stdout,r.stderr)
        return r.stdout+r.stderr
    report={'mode':'saved replay; no new external API calls','template':'course' if a.template else 'public-demo','topics':{}}
    inputs={}
    for t,n in [('git',8),('agents',2)]:
        log=run(t,'--record',ROOT/f'evidence/replay/{t}-research.json',*option,
                '--verify-execution','--speaker-notes','--output',ja)
        (ja/f'{t}-generation.log').write_text(log)
        j=ja/f'{t}.pptx';m=ja/f'{t}-claim-map.json';dest=d/t
        h=(sha(j.read_bytes()),sha(m.read_bytes()))
        common=['--pptx',j,'--claim-map',m]
        run('english-version',*common,'--output',dest)
        en=dest/f'{t}-en.pptx';em=dest/'english-map.json'
        run('verify-english',*common,'--english-pptx',en,'--english-map',em,'--output',d/f'verify-{t}')
        results=read_json(d/f'verify-{t}/english-verification.json')
        assert results['passed'] and results['claims']==27 and results['visuals']==4 and results['examples']==n
        assert results['unverified_claims']==(10 if t=='git' else 6)
        assert read_json(ja/f'{t}-execution-report.json')['counts']['passed']==n
        assert read_json(ja/f'{t}-notes-report.json')['counts']=={'matched':30,'conflict':0}
        assert read_json(ja/f'{t}-run.json')['api_calls']==0
        assert h==(sha(j.read_bytes()),sha(m.read_bytes()))
        results.update(original_unchanged=True,japanese_execution_passed=n,api_calls=0)
        inputs[t]=(j,m,en,em)
        report['topics'][t]=results
        # Plain accessible readback from PPTX, not a separately generated note.
        (dest/'notes-readback.md').write_text('\n\n'.join(
            f'## {i}. {row["title_en"]}\n\n'+body(s).text for i,(s,row) in
            enumerate(zip(Presentation(en).slides,read_json(em)['rows']),1)),encoding='utf-8')
    neg=d/'negative';neg.mkdir()
    j,m,en,em=inputs['git']
    edited=neg/'modified-japanese.pptx';deck=Presentation(j)
    body(deck.slides[4]).paragraphs[1].runs[0].text='Edited by instructor';deck.save(edited)
    log=run('english-version','--pptx',edited,'--claim-map',m,'--output',neg/'blocked',code=1)
    assert not (neg/'blocked').exists()
    (neg/'edited-japanese.log').write_text(log)
    log=run('english-version','--pptx',j,'--claim-map',inputs['agents'][1],'--output',neg/'wrong',code=1)
    assert not (neg/'wrong').exists()
    (neg/'wrong-map.log').write_text(log)
    # Change English content and verify it cannot masquerade as the approved edition.
    modified=neg/'modified-english.pptx';deck=Presentation(en)
    next(s for s in deck.slides[4].shapes if s.name=='claim:git-03').text='Changed after generation'
    deck.save(modified)
    run('verify-english','--pptx',j,'--claim-map',m,'--english-pptx',modified,'--english-map',em,
        '--output',neg/'verify-modified',code=2)
    assert not read_json(neg/'verify-modified/english-verification.json')['passed']
    report['negative']={'edited_japanese':'blocked; no output','wrong_map':'blocked; no output','edited_english':'verification failed'}
    if a.render:
        for kind in ('render','notes-pages'):
            dest=d/kind;dest.mkdir()
            f='pdf:impress_pdf_Export'
            if kind=='notes-pages':
                f+=':{"ExportNotesPages":{"type":"boolean","value":"true"},"ExportOnlyNotesPages":{"type":"boolean","value":"true"}}'
            r=subprocess.run(['soffice','-env:UserInstallation=file://'+str(d/('lo-'+kind)),
                '--headless','--convert-to',f,'--outdir',str(dest),*[str(x[2]) for x in inputs.values()]],
                check=True,capture_output=True,text=True)
            (dest/'render.log').write_text(r.stdout+r.stderr)
        for t,(_,_,en,em) in inputs.items():
            report['topics'][t].update(display(en,d/'render'/f'{t}-en.pdf',d/'notes-pages'/f'{t}-en.pdf',read_json(em)['rows']))
    write_json(d/'verification.json',report)
    print(report)


if __name__=='__main__':
    main()
