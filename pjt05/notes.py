"""O-4: editable, evidence-linked, deterministic lecturer notes."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from pptx import Presentation
from pptx.oxml.xmlchemy import OxmlElement
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Pt

from .core import STATUSES, read_json, write_json

ROOT = Path(__file__).resolve().parents[1]
FONT = 'Noto Sans CJK JP'


def digest(value):
    return sha256(value.encode('utf-8')).hexdigest()


def source_ref(source_id, source):
    url = urlsplit(source['url'])
    if url.scheme != 'https' or not url.hostname or url.username is not None:
        raise ValueError('ノートの出典URLは認証情報のないHTTPSに限ります')
    return dict(source_id=source_id, **{k: source[k] for k in ('title','locator','url','retrieved_at')})


def paragraph(kind, text, url=None):
    return dict(kind=kind, text=text, **({'url':url} if url else {}))


def make_paragraphs(cues, sources, review=None):
    result = [paragraph('heading','話す要点'), *[paragraph('bullet', s) for s in cues]]
    if review:
        result += [paragraph('blank',''), paragraph('heading','講師確認（読み上げ用ではありません）'),
                   *[paragraph('bullet', s) for s in review]]
    result += [paragraph('blank',''), paragraph('blank',''), paragraph('heading','出典')]
    for source in sources:
        text = (f'[{source["source_id"]}] {source["title"]} / {source["locator"]}'
                f'（取得 {source["retrieved_at"]}）\n{source["url"]}')
        # A single native paragraph with two text runs; URL is an editable hyperlink.
        result.append(paragraph('source', text.replace('\n',' '), source['url']))
    return result


def lesson_row(card, item, position, *, after_update=False):
    spec = read_json(ROOT/'topics/speaker-cues.json').get(card['id'], {})
    source = item['evidence']
    status, reason = item['verdict']['status'], item['verdict']['reason']
    matched = all(spec.get(k)==v for k,v in {
        'title':item['slide_title'], 'claim':item['claim'],
        'source_id':source['source_id'], 'url':source['url']}.items())
    cue = spec['cue'] if matched else (
        'このスライドの論点を具体例に結び付け、本文と該当する根拠を確認してから説明する。')
    # Cues should remain useful also with --no-visuals / no O-3 examples.
    cues = [cue, '演習：'+card['exercise'], '発問：'+card['check']]
    if position.get('visual'):
        cues.append('「'+position['visual']['heading']+'」の見方を示し、図表の前提を説明する。')
        if position['visual']['kind']=='chart':
            cues.append('仮想演習の数値を実測値として説明しない。')
    if position.get('execution'):
        e = position['execution']
        cues.append('実行例の前提：'+e['fixture']+'。期待：'+e['expected']+
                    '。実行の判定はR-2レポートで確認する。')
    if status != STATUSES[0]:
        cues.insert(0,'この本文は要確認。元資料を確認するまでは事実として断定しない。')
    review = [f'主張ID {card["id"]} ／ 判定：{status} ／ {reason}',
              ('本文案（未確認）：' if status != STATUSES[0] else '照合した本文：')+item['claim']]
    if card.get('learning_cue'):
        review.append('追加説明案（要講師確認）：'+card['learning_cue'])
    if card.get('learning_answer'):
        review.append('発問の解説案（要講師確認）：'+card['learning_answer'])
    if after_update:
        review.append('部分更新後の本文と出典です。演習・発問の適合性は講師が再確認してください。')
    sources = [source_ref(source['source_id'],source)]
    for fact in card.get('fact_supplements', []):
        ref = source_ref(fact['source_id'], fact['source'])
        if fact['status'] not in STATUSES or not fact.get('reason') or not fact.get('claim'):
            raise ValueError('補足事実の判定・理由・本文が必要です')
        review.append(f"補足事実 [{ref['source_id']}] {fact['status']}：{fact['claim']} ／ {fact['reason']}")
        if ref not in sources:
            sources.append(ref)
    return {'slide_id':position['slide_id'],'slide_number':position['slide_number'],
            'slide_title':item['slide_title'],'claim_id':card['id'],
            'claim':item['claim'],'verdict':item['verdict'],'exercise':card['exercise'],'check':card['check'],
            'mode':'curated' if matched else 'record-fallback',
            'sources':sources,'paragraphs':make_paragraphs(cues,sources,review)}


def summary_row(slide, number, title, cues, refs):
    return {'slide_id':slide.slide_id,'slide_number':number,'slide_title':title,
            'claim_id':None,'mode':'overview','sources':refs,
            'paragraphs':make_paragraphs(cues,refs)}


def body(slide):
    if not slide.has_notes_slide or slide.notes_slide.notes_text_frame is None:
        raise ValueError('PowerPoint標準のノート本文がありません')
    return slide.notes_slide.notes_text_frame


def note_fingerprint(slide):
    frame = body(slide)
    # XML also detects formatting edits; URLs are resolved separately from relationship IDs.
    links = [r.hyperlink.address or '' for p in frame.paragraphs for r in p.runs]
    return digest(frame._txBody.xml+'\n'+'\n'.join(links))


def install(slide, row):
    frame = slide.notes_slide.notes_text_frame
    if frame is None:
        raise ValueError('テンプレートにノート本文プレースホルダーがありません')
    frame.clear()
    part = slide.notes_slide.part
    # Clearing paragraphs does not automatically remove old hyperlink relationships.
    for rel in list(part.rels.values()):
        if rel.reltype == RT.HYPERLINK and not part._element.xpath(f'.//*[@r:id="{rel.rId}"]'):
            part.drop_rel(rel.rId)
    for i,entry in enumerate(row['paragraphs']):
        p = frame.paragraphs[0] if i==0 else frame.add_paragraph()
        prop = p._p.get_or_add_pPr()
        if entry['kind'] in ('bullet','source'):
            prop.set('marL','190500')
            prop.set('indent','-127000')
            marker = OxmlElement('a:buChar')
            marker.set('char','•')
        else:
            marker = OxmlElement('a:buNone')
        prop.append(marker)
        if entry['kind']=='blank':
            continue
        def run(text, url=None):
            r = p.add_run()
            r.text = text
            r.font.name = FONT
            r.font.size = Pt(12)
            r.font.bold = entry['kind']=='heading'
            if url:
                r.hyperlink.address = url
        if entry.get('url'):
            url = entry['url']
            if not entry['text'].endswith(url):
                raise ValueError('出典表示とリンク先が一致しません')
            run(entry['text'][:-len(url)])
            run(url,url)
        else:
            run(entry['text'])
    row['text_sha256'] = digest(frame.text)
    row['body_sha256'] = note_fingerprint(slide)


def generate(presentation, record, cards, checks, positions):
    """Generate only notes; slide shapes and master layouts are untouched."""
    rows = []
    def refs(indices):
        result = {}
        for i in indices:
            sid=cards[i]['source_id']
            result[sid]=source_ref(sid,record['sources'][sid])
        return list(result.values())
    topic=record['topic']
    opening = ('手元の作業からGitHubでの共有・提出までを、練習用リポジトリでたどる。'
               if topic=='git' else '何をモデルに任せ、何をアプリケーション側や人が確認するかを考える講義として導入する。')
    rows.append(summary_row(presentation.slides[0],1,record['title'],[
        opening, '対象：'+record['audience']+'。受講生の経験を短く確認する。',
        '到達目標：'+record['objectives']+'。出典は講義構成を確認するための主要参照資料。'
    ],refs([0,26])))
    sections=list(dict.fromkeys(c['section'] for c in cards))
    rows.append(summary_row(presentation.slides[1],2,'この講義の進め方',[
        '学習順序を示す：'+'、'.join(sections)+'。',
        '演習と発問では、操作・判断の根拠を受講生自身の言葉で説明してもらう。',
        '下の出典は生成時の講義構成用資料。詳細な出典は各本文スライドのノートで確認する。'
    ],refs([0,7,16,26])))
    for card,check,pos in zip(cards,checks,positions,strict=True):
        source=record['sources'][card['source_id']]
        item={'slide_title':card['title'],'claim':card['claim'],
              'evidence':dict(source,source_id=card['source_id']),
              'verdict':{'status':check['status'],'reason':check['reason']}}
        rows.append(lesson_row(card,item,pos))
    rows.append(summary_row(presentation.slides[-1],len(presentation.slides),'まとめと確認',[
        '到達目標を振り返る：'+record['objectives']+'。下の出典は生成時の振り返り用資料。',
        '受講生に自分の例で説明してもらい、曖昧な点は元資料と講座の案内に戻って確認する。',
        ('提出先・枝・ファイルの確認を練習の最後に行う。' if topic=='git'
         else 'どこで判断し、いつ停止し、人に何を渡すかを振り返る。')
    ],refs([0,12,26])))
    if len(rows)!=len(presentation.slides):
        raise ValueError('ノート件数とスライド枚数が一致しません')
    for slide,row in zip(presentation.slides,rows,strict=True):
        install(slide,row)
    return {'schema_version':1,'mode':'saved-claim-map-and-teaching-cues',
            'slides':{str(row['slide_number']):row for row in rows}}


def check_note(slide,row,item=None):
    if slide.slide_id!=row['slide_id']:
        raise ValueError('スライドIDとノート対応表が一致しません')
    frame=body(slide)
    if digest(frame.text)!=row['text_sha256'] or note_fingerprint(slide)!=row['body_sha256']:
        raise ValueError('ノートの文字列・書式・出典リンクが生成時と異なります（講師編集との競合）')
    if len(frame.paragraphs)!=len(row['paragraphs']):
        raise ValueError('ノート段落数が一致しません')
    for p,e in zip(frame.paragraphs,row['paragraphs'],strict=True):
        if p.text!=e['text']:
            raise ValueError('ノート本文が対応表と異なります')
        expected=[e['url']] if e.get('url') else []
        actual=[r.hyperlink.address for r in p.runs if r.hyperlink.address]
        if actual!=expected:
            raise ValueError('ノート出典リンクが一致しません')
        native_bullet=bool(p._p.xpath('./a:pPr/a:buChar'))
        if native_bullet!=(e['kind'] in ('bullet','source')):
            raise ValueError('ノート段落の箇条書き設定が一致しません')
        if e['kind']=='heading' and not all(r.font.bold for r in p.runs):
            raise ValueError('ノート見出し設定が一致しません')
    expected_sources = [e for e in make_paragraphs([], row['sources']) if e['kind']=='source']
    if not expected_sources or [e for e in row['paragraphs'] if e['kind']=='source']!=expected_sources:
        raise ValueError('ノートの出典記載と対応表が一致しません')
    if item is not None:
        if any(row[k]!=item[k] for k in ('slide_title','claim','verdict')):
            raise ValueError('ノートの本文・判定が主張対応表と一致しません')
        source=item['evidence']
        if not row['sources'] or row['sources'][0]!=source_ref(source['source_id'],source):
            raise ValueError('ノート出典が主張対応表と一致しません')


def verify(path,mapping):
    from .update import open_deck, locate
    deck=open_deck(path,mapping)
    manifest=mapping.get('speaker_notes')
    if not manifest or manifest['schema_version']!=1:
        raise ValueError('O-4ノート対応表がありません。--speaker-notes で生成してください')
    by_page={v['pptx']['slide_number']:(cid,v) for cid,v in mapping['claims'].items()}
    if set(manifest['slides'])!={str(n) for n in range(1,len(deck.slides)+1)}:
        raise ValueError('スライド数とノート対応表の件数が一致しません')
    results=[]
    for n,slide in enumerate(deck.slides,1):
        row=manifest['slides'][str(n)]
        try:
            cid,item=by_page.get(n,(None,None))
            if row['claim_id']!=cid or row['slide_number']!=n:
                raise ValueError('主張IDまたはページ番号が一致しません')
            if item:
                locate(deck,item,cid)
            check_note(slide,row,item)
            state,reason='matched','ノート本文・出典リンク・書式と対応表が一致'
        except (ValueError,KeyError,TypeError) as err:
            state,reason='conflict',str(err)
        results.append({'slide_number':n,'slide_id':slide.slide_id,'claim_id':row.get('claim_id'),
                        'mode':row.get('mode'),'state':state,'reason':reason,
                        'sources':row.get('sources',[]),'text_sha256':row.get('text_sha256')})
    return {'schema_version':1,'topic':mapping['topic'],'deck_id':mapping['deck_id'],
            'pptx_sha256':sha256(path.read_bytes()).hexdigest(),
            'rows':results,'counts':{state:sum(r['state']==state for r in results)
                                    for state in ('matched','conflict')}}


def cli(argv):
    from .review import write_review
    parser=ArgumentParser(description='PowerPoint標準ノートと生成時の対応表を照合')
    parser.add_argument('--pptx',required=True,type=Path)
    parser.add_argument('--claim-map',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args(argv)
    try:
        if args.output.exists() or args.output.resolve().is_relative_to(ROOT):
            raise ValueError('リポジトリ外の存在しない出力ディレクトリを指定してください')
        mapping=read_json(args.claim_map)
        report=verify(args.pptx,mapping)
        args.output.mkdir(parents=True)
        write_json(args.output/'notes-report.json',report)
        write_review(args.output/'review.html',mapping['title'],mapping,notes_report=report)
    except (ValueError,KeyError,TypeError,OSError) as err:
        parser.exit(1,f'検証できませんでした。{err}\n')
    print(report['counts'])
    return 2 if report['counts']['conflict'] else 0
