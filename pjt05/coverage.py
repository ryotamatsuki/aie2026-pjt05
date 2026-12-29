"""Post-save coverage of editable slide content. Unverified material stays in draft."""
from collections import Counter
from hashlib import sha256
from html import escape
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from .core import STATUSES, corrupted_command, write_json
from .semantic import judge


def fragments(shapes, prefix=''):
    for shape in shapes:
        key = f'{prefix}{shape.shape_id}:{shape.name}'
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from fragments(shape.shapes, key + '/')
        elif shape.has_table:
            for i, row in enumerate(shape.table.rows, 1):
                for j, cell in enumerate(row.cells, 1):
                    yield f'{key}/R{i}C{j}', cell.text
        elif shape.has_chart:
            # Include cached labels, series values and rich-text titles.
            for i, node in enumerate(shape.chart._chartSpace.xpath('.//c:v | .//a:t'), 1):
                yield f'{key}/chart/{i}', node.text or ''
        elif shape.has_text_frame:
            if prefix.startswith('notes/'):
                for i, paragraph in enumerate(shape.text_frame.paragraphs, 1):
                    yield f'{key}/paragraph/{i}', paragraph.text
            else:
                yield key, shape.text
        elif shape.shape_type in (MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.EMBEDDED_OLE_OBJECT):
            yield key, '[画像・埋込オブジェクトを目視確認]'


def inventory(path, mapping, english=None):
    deck = Presentation(path)
    pages = {v['pptx']['slide_number']: (cid, v) for cid, v in mapping['claims'].items()}
    translations = {row['claim_id']: row for row in english or [] if row.get('claim_id')}
    rows = []
    missing = set(mapping['claims'])
    for number, slide in enumerate(deck.slides, 1):
        cid, item = pages.get(number, (None, {}))
        parts = list(fragments(slide.shapes))
        if slide.has_notes_slide:
            parts.extend(fragments(slide.notes_slide.shapes, 'notes/'))
        for key, raw in parts:
            if not raw.strip():
                continue
            status, reason = STATUSES[2], '本文以外の候補。事実性・根拠を講師が確認'
            source = item.get('evidence', {})
            if item:
                pos = item['pptx']['elements']['claim']
                expected = translations[cid]['claim_en'] if english else item['claim']
                if key == f"{pos['shape_id']}:{pos['shape_name']}" and raw == expected and cid in missing:
                    missing.remove(cid)
                    status = item['verdict']['status']
                    reason = ('承認対訳・日本語判定を継承。' if english else '') + item['verdict']['reason']
                elif key.startswith('notes/'):
                    reason = 'ノートの補足・出典を確認'
                elif '/chart/' in key or '/R' in key:
                    reason = '図表の値・単位・対象を確認'
                if not english and ':claim:' not in key and source.get('notes'):
                    decision = judge(raw, source)
                    if decision.status != STATUSES[2] and not corrupted_command(raw, source):
                        status, reason = decision.status, decision.reason
                        if decision.note_index is not None:
                            reason = f"要点{decision.note_index}：{reason}"
            if cid in mapping.get('manual_conflicts', {}):
                status, reason = STATUSES[2], '講師編集後の内容は未照合'
            if raw in {'要点', '試してみる', '考えてみる', '講師確認用ドラフト',
                       'Key point', 'Try it', 'Think about it', '話す要点'} and ':claim:' not in key:
                status, reason = '非事実', '固定の操作見出し'
            rows.append(dict(slide=number, location=key, text=raw, related_claim=cid,
                             source_id=source.get('source_id'), url=source.get('url'), locator=source.get('locator'),
                             status=status, reason=reason))
    for cid in missing.intersection(mapping.get('manual_conflicts', {})):
        rows.append(dict(slide=mapping['claims'][cid]['pptx']['slide_number'],
                         location='manual-conflict', text=cid, related_claim=cid,
                         source_id=None, url=None, status=STATUSES[2],
                         reason='講師編集により照合対象が変更・欠落'))
        missing.remove(cid)
    if missing:
        raise ValueError('描画後の主張が欠落または変更されています: ' + ', '.join(sorted(missing)))
    return {'deck_sha256': sha256(path.read_bytes()).hexdigest(), 'distribution_ready': False,
            'counts': dict(Counter(r['status'] for r in rows)), 'items': rows}


def publish(path, mapping, html, english=None):
    data = inventory(path, mapping, english)
    dest = path.with_name(path.stem + '-coverage.json')
    write_json(dest, data)
    pending = [r for r in data['items'] if r['status'] in STATUSES[1:]]
    lines = ['<section id="coverage"><h2>配布保留 ・ 描画後の全要素確認</h2>',
             f'<p>本文の集計とは別に、要確認 {len(pending)} 要素（重複・見出しを含む）。'
             '各ページで事実かどうかと根拠を確認してください。関連出典は支持の証明ではありません。</p>']
    for n in sorted({r['slide'] for r in pending}):
        lines.append(f'<details><summary>p.{n}</summary><ul>')
        for row in pending:
            if row['slide'] == n:
                lines.append('<li>' + escape(' ｜ '.join(row[k] for k in ('location','text','status','reason'))) + '</li>')
        lines.append('</ul></details>')
    lines.append('</section>')
    text = html.read_text(encoding='utf-8')
    marker = '</main>' if '</main>' in text else '</html>'
    if marker not in text:
        raise ValueError('確認レポートの挿入位置がありません')
    html.write_text(text.replace(marker, ''.join(lines) + marker, 1), encoding='utf-8')
