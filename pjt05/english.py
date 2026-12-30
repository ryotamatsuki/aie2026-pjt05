"""O-5: loss-aware, editable English edition of the two frozen O-4 lessons.

A reviewed bilingual phrase catalog is bound to the replay content, not to
mutable claim IDs. New/edited evidence or content fails closed.
"""
from argparse import ArgumentParser
from copy import deepcopy
from hashlib import sha256
from html import escape
from io import BytesIO
import json
from pathlib import Path
import re
from uuid import uuid4
from zipfile import ZipFile

from lxml import etree
from pptx import Presentation
from pptx.util import Pt

from .core import read_json, write_json
from .notes import body, verify as verify_notes
from .update import open_deck

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'topics/english.json'
BASELINE = ROOT / 'topics/english-baseline.json'
JP = re.compile(r'[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]')
NS = {'x': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def sha(data):
    return sha256(data).hexdigest()


def fingerprint(obj):
    return sha(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode())


def translate(text, catalog):
    if text in catalog:
        return catalog[text]
    if not JP.search(text):
        return text
    # Review, source and note fields are compositional; source names and URLs
    # are not generated afresh.
    def tr(t):
        return translate(t, catalog)
    for ja, en in [('演習：','Exercise: '), ('発問：','Question: '),
                   ('照合した本文：','Checked claim: '), ('本文案（未確認）：','Draft claim (unverified): '),
                   ('期待する結果：','Expected: ')]:
        if text.startswith(ja):
            return en + tr(text[len(ja):])
    if text.startswith('出典　'):
        title, locator = text[3:].split('　｜　', 1)
        return 'Source: '+tr(title)+' | '+tr(locator)
    if text.startswith('講師確認　'):
        status, reason = text[len('講師確認　'):].split('　', 1)
        return 'Instructor review: '+tr(status)+' — '+tr(reason)
    if text.startswith('主張ID '):
        cid, status, reason = text.split(' ／ ')
        return cid.replace('主張ID','Claim ID')+' / Verdict: '+tr(status.removeprefix('判定：'))+' / '+tr(reason)
    if text.startswith('「') and text.endswith('」の見方を示し、図表の前提を説明する。'):
        heading = text[1:].split('」',1)[0]
        return 'Explain how to read “'+tr(heading)+'” and its assumptions.'
    if text.startswith('実行例の前提：'):
        fixture, expected = text[len('実行例の前提：'):].removesuffix('。実行の判定はR-2レポートで確認する。').split('。期待：',1)
        return 'Example setup: '+tr(fixture)+'. Expected: '+tr(expected)+'. Check execution verdict in the R-2 report.'
    for start, end, before, after in [
        ('対象：','。受講生の経験を短く確認する。','Audience: ','. Briefly check learners’ experience.'),
        ('到達目標：','。出典は講義構成を確認するための主要参照資料。','Objectives: ','. Sources are key references for the lesson structure.'),
        ('到達目標を振り返る：','。下の出典は生成時の振り返り用資料。','Recap objectives: ','. The sources below informed the recap.')]:
        if text.startswith(start) and text.endswith(end):
            return before+tr(text[len(start):-len(end)])+after
    if text.startswith('学習順序を示す：'):
        return 'Show the learning sequence: '+ '; '.join(tr(x) for x in text[len('学習順序を示す：'):-1].split('、'))+'.'
    if text.startswith('出典・条件: '):
        basis,url=text[len('出典・条件: '):].rsplit(' / ',1)
        return 'Source and assumptions: '+tr(basis)+' / '+url
    if '（取得 ' in text:
        prefix, rest=text.split('（取得 ',1)
        name, locator=prefix.rsplit(' / ',1)
        return tr(name)+' / '+tr(locator)+' (accessed '+rest.replace('） ',') ',1)
    raise ValueError('No approved English phrase: '+repr(text))


def workbook_content(chart):
    """Canonical relevant workbook XML: cells, numeric values and shared strings."""
    with ZipFile(BytesIO(chart.part.chart_workbook.xlsx_part.blob)) as z:
        return {n: sha(z.read(n)) if n!='xl/sharedStrings.xml' else
                [x.text or '' for x in etree.fromstring(z.read(n)).xpath('//x:t', namespaces=NS)]
                for n in z.namelist() if n.startswith('xl/worksheets/') or n=='xl/sharedStrings.xml'}


def translate_workbook(chart, catalog):
    out=BytesIO()
    with ZipFile(BytesIO(chart.part.chart_workbook.xlsx_part.blob)) as src, ZipFile(out,'w') as dest:
        for info in src.infolist():
            data=src.read(info.filename)
            if info.filename=='xl/sharedStrings.xml':
                root=etree.fromstring(data)
                for node in root.xpath('//x:t', namespaces=NS):
                    node.text=translate(node.text or '',catalog)
                data=etree.tostring(root,encoding='UTF-8',xml_declaration=True)
            dest.writestr(info,data)
    chart.part.chart_workbook.update_from_xlsx_blob(out.getvalue())


def frame_content(frame):
    return [[(r.text,r.hyperlink.address) for r in p.runs] for p in frame.paragraphs]


def slide_content(slide, number, geometry=False):
    result=[]
    for s in slide.shapes:
        if s.has_text_frame:
            if not geometry and (not s.text or s.text==str(number)):
                continue
            obj=['text',frame_content(s.text_frame)]
        elif s.has_table:
            obj=['table',[[frame_content(s.table.cell(i,j).text_frame)
                          for j in range(len(s.table.columns))] for i in range(len(s.table.rows))]]
        elif s.has_chart:
            obj=['chart',s.chart._element.xml,workbook_content(s.chart)]
        elif geometry:
            obj=['other',str(s.shape_type)]
        else:
            continue
        if geometry:
            obj += [s.shape_id,s.name,int(s.left),int(s.top),int(s.width),int(s.height),s._element.xml]
        result.append(obj)
    result.append(['notes',frame_content(body(slide))]+([body(slide)._txBody.xml] if geometry else []))
    return result


def baseline(deck,mapping):
    # Ignore only course/public layout-specific positions and IDs. Bind all
    # content, source metadata, verdicts, visual specs, code and notes.
    claims={}
    for cid,item in mapping['claims'].items():
        row={k:v for k,v in item.items() if k!='pptx'}
        pos=item['pptx']
        row['page']=pos['slide_number']
        if 'visual' in pos: row['visual']=pos['visual']['spec']
        if 'execution' in pos:
            row['execution']={k:pos['execution'][k] for k in ('code','fixture','expected','kind')}
        claims[cid]=row
    notes={n:{k:v for k,v in r.items() if k not in ('slide_id','text_sha256','body_sha256')}
           for n,r in mapping['speaker_notes']['slides'].items()}
    return fingerprint({'claims':claims,'notes':notes,
                        'content':[slide_content(s,n) for n,s in enumerate(deck.slides,1)]})


def fit_frame(frame, width, height):
    # Conservative font-size bounds for English wrapping; retain every
    # paragraph and link. No text is clipped or silently omitted by design.
    # Width estimation at 0.52 em average, with 10% headroom.
    import math
    w=(width-frame.margin_left-frame.margin_right)/12700
    h=(height-frame.margin_top-frame.margin_bottom)/12700
    if w<=0 or h<=0: return
    paragraphs=[p for p in frame.paragraphs if p.text]
    if not paragraphs: return
    sizes=[r.font.size.pt for p in paragraphs for r in p.runs if r.font.size]
    if not sizes: return
    start=min(sizes)
    if start<10: return
    for size in range(int(start),9,-1):
        chars=max(1,int(w/(size*.57)))
        lines=0
        for p in paragraphs:
            count=1; used=0
            for word in p.text.split():
                length=len(word)
                if used and used+1+length>chars: count+=1;used=0
                if length>chars: count+=math.ceil(length/chars)-1;length=(length-1)%chars+1
                used+=length+bool(used)
            lines+=count
        if lines*size*1.19<=h or size==10:
            for p in paragraphs:
                for r in p.runs:
                    if r.font.size: r.font.size=Pt(min(r.font.size.pt,size))
            break


def localize_frame(frame, catalog):
    changed=False
    for p in frame.paragraphs:
        for r in p.runs:
            en=translate(r.text,catalog)
            if en!=r.text:
                r.text=en
                changed=True
    return changed


def localize(deck,mapping,catalog):
    rows=[]
    for n,s in enumerate(deck.slides,1):
        for shape in s.shapes:
            if shape.has_text_frame:
                if shape.name.startswith('execution:'):
                    continue # executable code must be byte-for-byte unchanged
                if localize_frame(shape.text_frame,catalog):
                    fit_frame(shape.text_frame,shape.width,shape.height)
            elif shape.has_table:
                for i,row in enumerate(shape.table.rows):
                    for j,cell in enumerate(row.cells):
                        if localize_frame(cell.text_frame,catalog):
                            fit_frame(cell.text_frame,shape.table.columns[j].width,row.height)
            elif shape.has_chart:
                for v in shape.chart._element.xpath('.//c:strCache/c:pt/c:v'):
                    v.text=translate(v.text,catalog)
                translate_workbook(shape.chart,catalog)
        localize_frame(body(s),catalog)
        for p in body(s).paragraphs:
            for r in p.runs:
                r.font.size=Pt(11)
        note=mapping['speaker_notes']['slides'][str(n)]
        cid=note['claim_id']
        item=mapping['claims'].get(cid)
        row={'slide_number':n,'slide_id':s.slide_id,'claim_id':cid,
             'title_ja':note['slide_title'],'title_en':translate(note['slide_title'],catalog),
             'sources':[{**src,'locator_en':translate(src['locator'],catalog)} for src in note['sources']],
             'notes_ja':[p['text'] for p in note['paragraphs']],
             'notes_en':[p.text for p in body(s).paragraphs]}
        if item:
            row.update(claim_ja=item['claim'],claim_en=translate(item['claim'],catalog),
                       verdict_ja=item['verdict'],verdict_en={k:translate(v,catalog) for k,v in item['verdict'].items()},
                       evidence=deepcopy(item['evidence']),
                       exercise_ja=note['exercise'],exercise_en=translate(note['exercise'],catalog),
                       question_ja=note['check'],question_en=translate(note['check'],catalog),
                       visual=item['pptx'].get('visual'),execution=item['pptx'].get('execution'))
        rows.append(row)
    deck.core_properties.title=translate(mapping['title'],catalog)
    deck.core_properties.subject='Draft for instructor review'
    deck.core_properties.language='en-US'
    return rows


def native_invariants(original, converted):
    """Independent structural comparison, not just the translated expectation."""
    checks = dict(slide_order=True, shapes_geometry=True, source_links=True,
                  executable_code=True, numeric_chart_values=True, workbook_cells=True,
                  all_generated_text_english=True)
    checks['slide_order'] = ([s.slide_id for s in original.slides] ==
                             [s.slide_id for s in converted.slides])
    checks['shapes_geometry'] = (original.slide_width,original.slide_height)==(converted.slide_width,converted.slide_height)
    def shape_key(s):
        return (s.shape_id,s.name,s.shape_type,s.left,s.top,s.width,s.height)
    def links(frame):
        return [r.hyperlink.address for p in frame.paragraphs for r in p.runs if r.hyperlink.address]
    for old,new in zip(original.slides,converted.slides):
        checks['shapes_geometry'] &= [shape_key(s) for s in old.shapes]==[shape_key(s) for s in new.shapes]
        checks['source_links'] &= links(body(old))==links(body(new))
        checks['all_generated_text_english'] &= not bool(JP.search(body(new).text))
        for a,b in zip(old.shapes,new.shapes):
            if a.has_text_frame and b.has_text_frame:
                checks['source_links'] &= links(a.text_frame)==links(b.text_frame)
                checks['all_generated_text_english'] &= not bool(JP.search(b.text))
                if a.name.startswith('execution:'):
                    checks['executable_code'] &= a.text==b.text
            elif a.has_table and b.has_table:
                checks['all_generated_text_english'] &= all(not JP.search(c.text) for c in b.table.iter_cells())
            elif a.has_chart and b.has_chart:
                def numeric(c):
                    return [v.text for v in c._element.xpath('.//c:numCache/c:pt/c:v | .//c:f')]
                checks['numeric_chart_values'] &= numeric(a.chart)==numeric(b.chart)
                x,y=workbook_content(a.chart),workbook_content(b.chart)
                checks['workbook_cells'] &= {k:v for k,v in x.items() if k!='xl/sharedStrings.xml'}=={k:v for k,v in y.items() if k!='xl/sharedStrings.xml'}
                checks['all_generated_text_english'] &= all(not JP.search(v) for v in y['xl/sharedStrings.xml'])
                checks['all_generated_text_english'] &= all(not JP.search(v.text or '') for v in b.chart._element.xpath('.//c:strCache/c:pt/c:v'))
    # Verify actual unmodified course slide masters and layouts independently.
    return {k:bool(v) for k,v in checks.items()}


def validated(path,map_path):
    m=read_json(map_path)
    deck=open_deck(path,m)
    if verify_notes(path,m)['counts']['conflict']:
        raise ValueError('Japanese PPTX and O-4 claim-map differ')
    if m['topic'] not in ('git','agents') or baseline(deck,m)!=read_json(BASELINE)[m['topic']]:
        raise ValueError('Not the approved O-4 replay content; update and review the bilingual catalog before translation')
    return deck,m


def expected(path,map_path):
    deck,m=validated(path,map_path)
    catalog=read_json(CATALOG)
    rows=localize(deck,m,catalog)
    return deck,m,rows


def signature(deck):
    return fingerprint([slide_content(s,n,True) for n,s in enumerate(deck.slides,1)])


def build(path,map_path,out):
    deck,m,rows=expected(path,map_path)
    deck.core_properties.identifier=str(uuid4())
    out.mkdir(parents=True)
    target=out/(m['topic']+'-en.pptx')
    deck.save(target)
    reopened=Presentation(target)
    if signature(reopened)!=signature(deck):
        raise ValueError('English deck changed after saving')
    manifest={'schema_version':1,'topic':m['topic'],'source_deck_id':m['deck_id'],
              'source_sha256':sha(path.read_bytes()),'source_map_sha256':sha(map_path.read_bytes()),
              'catalog_sha256':sha(CATALOG.read_bytes()),'english_deck_id':deck.core_properties.identifier,
              'english_sha256':sha(target.read_bytes()),'english_signature':signature(reopened),'rows':rows}
    write_json(out/'english-map.json',manifest)
    write_comparison(out/'comparison.html',manifest)
    from .coverage import publish
    from .baseline import capture
    publish(target, dict(m,generated_baseline=capture(target)), out / 'comparison.html', rows)
    return target


def write_comparison(path, manifest):
    """Local, self-contained requester-facing paired review (no external JS)."""
    esc=lambda v:escape(str(v),quote=True)
    parts=['<!doctype html><html lang="en"><meta charset="utf-8">',
           '<title>O-5 bilingual review</title><style>body{font:16px system-ui;max-width:1100px;margin:2rem auto;padding:0 1rem}table{border-collapse:collapse;width:100%;table-layout:fixed}td,th{border:1px solid #c7d2d8;padding:.6rem;vertical-align:top;overflow-wrap:anywhere}th{background:#eaf4f3}details{margin:1rem 0}summary{cursor:pointer;font-weight:bold}p{margin:.35rem 0}pre{white-space:pre-wrap}</style>',
           '<h1>O-5 bilingual review: '+esc(manifest['topic'])+'</h1>',
           '<p>Saved O-4 replay • Japanese and English are paired by the original claim ID. '
           'Not verified remains not verified. Source URLs and data values are unchanged.</p>']
    for row in manifest['rows']:
        parts.append(f'<details id="slide-{row['slide_number']}"><summary>'+esc(f'{row["slide_number"]}. {row["title_en"]} ({row["claim_id"] or "overview"})')+'</summary>')
        parts.append('<table><thead><tr><th>Japanese</th><th>English</th></tr></thead><tbody>')
        fields=[('title_ja','title_en'),('claim_ja','claim_en'),('exercise_ja','exercise_en'),('question_ja','question_en')]
        for ja,en in fields:
            if ja in row:parts.append('<tr><td>'+esc(row[ja])+'</td><td>'+esc(row[en])+'</td></tr>')
        if row.get('verdict_ja'):
            ja,en=row['verdict_ja'],row['verdict_en']
            parts.append('<tr><td>'+esc(ja['status']+' — '+ja['reason'])+'</td><td>'+esc(en['status']+' — '+en['reason'])+'</td></tr>')
        parts.append('<tr><td><strong>講師ノート</strong>'+''.join('<p>'+esc(v)+'</p>' for v in row['notes_ja'])+
                     '</td><td><strong>Speaker notes</strong>'+''.join('<p>'+esc(v)+'</p>' for v in row['notes_en'])+'</td></tr></tbody></table>')
        for src in row['sources']:
            parts.append('<p><a href="'+esc(src['url'])+'">'+esc(src['title'])+'</a> — '+esc(src['locator_en'])+' ('+esc(src['retrieved_at'])+')</p>')
        if row.get('execution'):
            parts.append('<p>Unchanged code:</p><pre>'+esc(row['execution']['code'])+'</pre>')
        if row.get('visual'):
            parts.append('<p>Native visual: '+esc(row['visual']['kind'])+' • '+esc(row['visual']['data_kind'])+'</p>')
        parts.append('</details>')
    path.write_text(''.join(parts)+'</html>',encoding='utf-8')


def verify(path,map_path,en,manifest_path):
    exp,m,rows=expected(path,map_path)
    manifest=read_json(manifest_path)
    actual=Presentation(en)
    checks={
        'japanese_pptx':sha(path.read_bytes())==manifest['source_sha256'],
        'japanese_claim_map':sha(map_path.read_bytes())==manifest['source_map_sha256'],
        'catalog':sha(CATALOG.read_bytes())==manifest['catalog_sha256'],
        'topic':m['topic']==manifest['topic'],
        'deck_ids':m['deck_id']==manifest['source_deck_id'] and actual.core_properties.identifier==manifest['english_deck_id'] and m['deck_id']!=actual.core_properties.identifier,
        'english_file':sha(en.read_bytes())==manifest['english_sha256'],
        'editable_objects_text_links_and_workbook':signature(actual)==signature(exp)==manifest['english_signature'],
        'bilingual_map':rows==manifest['rows'],
        'language':actual.core_properties.language=='en-US',
    }
    checks.update(native_invariants(Presentation(path),actual))
    with ZipFile(path) as a, ZipFile(en) as b:
        names=[n for n in a.namelist() if n.startswith(('ppt/slideMasters/','ppt/slideLayouts/','ppt/theme/'))]
        checks['template_master_layout_theme']=all(a.read(n)==b.read(n) for n in names)
    return {'topic':m['topic'],'passed':all(checks.values()),'checks':checks,
            'slides':len(rows),'claims':sum(r['claim_id'] is not None for r in rows),
            'visuals':sum(bool(r.get('visual')) for r in rows),'examples':sum(bool(r.get('execution')) for r in rows),
            'notes':len(rows),'unverified_claims':sum(r.get('verdict_en',{}).get('status')=='Not verified' for r in rows),
            'english_sha256':sha(en.read_bytes())}


def cli(action,argv):
    p=ArgumentParser(description='O-5: English edition of approved O-4 replay slides')
    p.add_argument('--pptx',type=Path,required=True)
    p.add_argument('--claim-map',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    if action=='verify-english':
        p.add_argument('--english-pptx',type=Path,required=True)
        p.add_argument('--english-map',type=Path,required=True)
    a=p.parse_args(argv)
    try:
        if a.output.exists() or a.output.resolve().is_relative_to(ROOT):
            raise ValueError('Use a new output directory outside the repository')
        if action=='english-version':
            print(build(a.pptx,a.claim_map,a.output))
        else:
            result=verify(a.pptx,a.claim_map,a.english_pptx,a.english_map)
            a.output.mkdir(parents=True)
            write_json(a.output/'english-verification.json',result)
            print(json.dumps(result,ensure_ascii=False))
            return 0 if result['passed'] else 2
    except (ValueError,KeyError,OSError,TypeError) as err:
        p.exit(1,f'O-5: {err}\n')
    return 0
