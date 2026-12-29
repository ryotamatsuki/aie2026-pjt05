"""Post-save coverage of editable slide content. Unverified material stays in draft."""
from collections import Counter
import re
from pptx.util import Inches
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
        shapes = {f'{x.shape_id}:{x.name}': x for x in slide.shapes}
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
            role = structural_role(key, raw, number, shapes, item, mapping, translations.get(cid), english)
            rows.append(dict(slide=number, location=key, text=raw, related_claim=cid,
                             role=role,
                             source_id=source.get('source_id'), url=source.get('url'), locator=source.get('locator'),
                             status=status, reason=reason))
    for cid in missing.intersection(mapping.get('manual_conflicts', {})):
        rows.append(dict(slide=mapping['claims'][cid]['pptx']['slide_number'],
                         location='manual-conflict', text=cid, related_claim=cid, role='body',
                         source_id=None, url=None, status=STATUSES[2],
                         reason='講師編集により照合対象が変更・欠落'))
        missing.remove(cid)
    if missing:
        raise ValueError('描画後の主張が欠落または変更されています: ' + ', '.join(sorted(missing)))
    return {'deck_sha256': sha256(path.read_bytes()).hexdigest(), 'distribution_ready': False,
            'counts': dict(Counter(r['status'] for r in rows)), 'items': rows}


# Priority is an independent presentation layer, never a new fact verdict.
FIXED = {'要点','試してみる','考えてみる','講師確認用ドラフト','Key point',
         'Try it','Think about it','実行例（練習用）','Execution example (practice)'}
RISK = re.compile(r"[0-9０-９]|[一二三四五六七八九十百千万]+(?:年|月|日|件|回|分|秒|個|時間|倍|割|％)|"
                  r"必ず|のみ|だけ|以[上下内外]|場合|条件|必要|禁止|不要|できな|しない|ではない|なく|ません|"
                  r"\b(?:not|never|only|must|unless|if|always|without|cannot|git|python|pip|curl|npm)\b|"
                  r"--[a-z]|[<>＝%％]", re.I)

def structural_role(key, raw, n, shapes, item, mapping, translation, english):
    refs = item.get('pptx', {}).get('elements', {})
    for role, ref in refs.items():
        if key == f"{ref['shape_id']}:{ref['shape_name']}":
            if role == 'claim':
                return 'body'
            if role == 'source' and not english and sha256(raw.encode()).hexdigest() == ref['text_sha256'] and key in shapes and any(run.hyperlink.address == item['evidence']['url'] for para in shapes[key].text_frame.paragraphs for run in para.runs):
                return 'source'
            if role == 'review' and not english and sha256(raw.encode()).hexdigest() == ref['text_sha256']:
                return 'review-copy'
    if key.startswith('notes/'):
        m = re.search(r'/paragraph/(\d+)$', key)
        if m and 'Slide Number Placeholder' in key and raw == str(n):
            return 'page'
        if m and 'Notes Placeholder' in key:
            idx = int(m.group(1))-1
            entries = mapping.get('speaker_notes', {}).get('slides', {}).get(str(n), {}).get('paragraphs', [])
            if idx < len(entries):
                entry = entries[idx]
                expected = entry['text']
                if english and translation and idx < len(translation.get('notes_en', [])):
                    expected = translation['notes_en'][idx]
                if raw == expected and entry['kind'] in ('heading','source'):
                    return 'heading' if entry['kind']=='heading' else 'source'
        return 'note'
    if ':visual:' in key or '/chart/' in key or '/R' in key:
        return 'visual'
    if ':execution' in key:
        return 'execution'
    shape = shapes.get(key)
    if shape is not None:
        # Match the positions and text of generated non-content labels, not strings alone.
        close=lambda x,y: abs(shape.left-Inches(x))<Inches(.02) and abs(shape.top-Inches(y))<Inches(.02)
        if close(11.94,6.86) and raw == str(n):
            return 'page'
        if raw in FIXED and any(close(x,y) for x,y in
            [(.75,5.40),(.95,1.40),(.95,1.52),(.74,2.56),(8.75,2.72),(8.75,4.20),(.95,3.42),(7,3.42)]):
            return 'heading'
    return 'other'


def prioritize(data, mapping, execution_report=None, notes_report=None):
    conflicts = mapping.get('manual_conflicts', {})
    items=data['items']
    for i,row in enumerate(items,1):
        row['id']=f'element-{i}'
        role=row['role']; status=row['status']; raw=row['text']
        if role=='body':
            priority='body_required' if status!=STATUSES[0] or row['related_claim'] in conflicts else 'body_checked'
            reason='本文の反証・保留・競合' if priority=='body_required' else '本文の既存照合結果'
            if row['related_claim'] in conflicts:
                reason+='：'+conflicts[row['related_claim']]
        elif row['related_claim'] in conflicts:
            priority,reason='other_required','講師編集との競合：'+conflicts[row['related_claim']]
        elif status==STATUSES[1]:
            priority,reason='other_required','反証'
        elif role in ('heading','page','source'):
            priority,reason='reference','生成時の役割・表示内容を照合した固定表記'
        elif role=='review-copy':
            priority,reason='recommended','本文判定を転記した表示（元の判定を参照）'
        elif role=='execution' or RISK.search(raw):
            priority,reason='other_required','条件・数値・日付・否定・実行内容の確認'
        else:
            priority,reason='recommended','図表・ノート・補足の意味を確認'
        row.update(priority=priority,priority_reason=reason)
    events=[]
    for row in (execution_report or {}).get('rows',[]):
        if row['state'] in ('failed','blocked','unavailable'):
            label={'failed':'実行不一致・失敗','blocked':'実行拒否','unavailable':'隔離環境なし（未実行）'}[row['state']]
            events.append(dict(slide=row['slide_number'],related_claim=row['claim_id'],location='O-3',text=label,
                               state=row['state'],reason=row['reason'],priority='other_required'))
    for row in (notes_report or {}).get('rows',[]):
        if row['state']=='conflict':
            events.append(dict(slide=row['slide_number'],location='O-4',text='講師ノート編集との競合',
                               state='conflict',reason=row['reason'],priority='other_required'))
    groups={}
    for row in items:
        # Body rows already represent the mapped claim once; mandatory occurrences stay separate.
        key=(row['priority'],row['text'],row['role'],row['status'],row['reason'],row.get('source_id'),
             row.get('url'),row.get('locator'),row['priority_reason'])
        if row['priority']=='body_required' and row['related_claim'] in conflicts:
            key=('body_required','manual-conflict',row['related_claim'])
        elif row['priority'] in ('body_required','other_required','body_checked'):
            key+=(row['id'],)
        groups.setdefault(key,[]).append(row['id'])
    data['mapped_verdicts']={cid:item['verdict'] for cid,item in mapping['claims'].items()}
    data['manual_conflicts']=conflicts
    data['events']=events
    data['groups']=[dict(priority=k[0],element_ids=v) for k,v in groups.items()]
    data['priority_counts']=dict(Counter(r['priority'] for r in items))
    data['display_counts']=dict(Counter(g['priority'] for g in data['groups']))
    return data


def priority_html(data, deck_name, audit_name):
    by_id={r['id']:r for r in data['items']}
    labels={'body_required':'本文の必須確認','other_required':'本文以外の必須確認',
            'recommended':'推奨確認','reference':'参考','body_checked':'照合済み本文（既存判定）'}
    def row_html(group):
        row=by_id[group['element_ids'][0]]
        links=' '.join(f'<a href="#slide-{by_id[rid]["slide"]}">p.{by_id[rid]["slide"]}</a> <a href="#{rid}">{escape(by_id[rid]["location"])}</a>' for rid in group['element_ids'])
        url=row.get('url')
        source=(f'<a href="{escape(url,quote=True)}">出典</a> {escape(row.get("locator") or "")}' if url and url.startswith('https://') else '関連出典なし')
        return f'<li><strong>{escape(row["status"])}</strong> {escape(row["text"])}<br>{escape(row["priority_reason"])} ｜ {escape(row["reason"])}<br>{source}<br>{links}</li>'
    lines=['<section id="coverage"><h2>配布保留 ｜ RC2 確認の優先順位</h2>',
           f'<p>元要素 {len(by_id)} 件。優先度は三値判定を変更しません。自動配布承認なし。講師の作業時間・短縮率は未測定。</p>',
           f'<p><a href="{escape(audit_name,quote=True)}">監査JSON</a> ｜ <a href="{escape(deck_name,quote=True)}">元PPTX</a></p>']
    lines.append('<p class="counts">'+ ' ｜ '.join(f'<a href="#priority-{key}">{label} {data['display_counts'].get(key,0)+sum(e['priority']==key for e in data['events'])} 件</a>' for key,label in labels.items())+'</p>')
    for key,label in labels.items():
        groups=[g for g in data['groups'] if g['priority']==key]
        events=[e for e in data['events'] if e['priority']==key]
        heading=f'{label} {len(groups)+len(events)} 件（元要素 {sum(len(g["element_ids"]) for g in groups)}・検証イベント {len(events)}）'
        lines.append(f'<details id="priority-{key}" {"open" if key.endswith("required") else ""}><summary><strong>{heading}</strong></summary><ul class="priority">')
        for e in events:
            lines.append(f'<li><a href="#slide-{e["slide"]}">p.{e["slide"]}</a> {escape(e["text"])}：{escape(e["reason"])}</li>')
        lines.extend(row_html(g) for g in groups)
        lines.append('</ul></details>')
    lines.append('<details><summary>全要素の監査明細（元判定・出現位置）</summary>')
    for n in sorted({r['slide'] for r in by_id.values()}):
        lines.append(f'<h3>p.{n} <a href="#slide-{n}">スライド別詳細</a></h3><ul>')
        for row in by_id.values():
            if row['slide']==n:
                lines.append(f'<li id="{row["id"]}">'+escape(' ｜ '.join(row[k] for k in ('location','text','status','reason','priority_reason')))+'</li>')
        lines.append('</ul>')
    lines.append('</details></section>')
    return ''.join(lines)


def publish(path, mapping, html, english=None, execution_report=None, notes_report=None):
    data=prioritize(inventory(path,mapping,english),mapping,execution_report,notes_report)
    dest=path.with_name(path.stem+'-coverage.json')
    write_json(dest,data)
    content=html.read_text(encoding='utf-8')
    section=priority_html(data,path.name,dest.name)
    if '<!--RC2-PRIORITY-->' in content:
        content=content.replace('<!--RC2-PRIORITY-->',section,1)
    elif '</h1>' in content:
        content=content.replace('</h1>','</h1>'+section,1)
    else:
        raise ValueError('確認レポートの挿入位置がありません')
    html.write_text(content,encoding='utf-8')
