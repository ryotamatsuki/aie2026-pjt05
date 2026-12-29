"""O-1: conservative, evidence-driven review followed by an explicit patch."""
from argparse import ArgumentParser
from copy import deepcopy
import re
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import ZipFile

from pptx import Presentation

from .core import STATUSES, compare_exact, normalize, read_json, write_json
from .review import write_review


def digest(text):
    return sha256(text.encode('utf-8')).hexdigest()


def open_deck(path, mapping):
    deck = Presentation(path)
    if not mapping.get('deck_id') or deck.core_properties.identifier != mapping['deck_id']:
        raise ValueError('PPTXとclaim-mapの識別子が一致しません。旧版は対応表付きで再生成してください。')
    return deck


def locate(deck, item, claim_id):
    ref = item['pptx']
    n = ref['slide_number']
    if not 1 <= n <= len(deck.slides) or deck.slides[n-1].slide_id != ref['slide_id']:
        raise ValueError(f'{claim_id}: スライドID・位置が一致しません')
    slide = deck.slides[n-1]
    found = {}
    for role, element in ref['elements'].items():
        matches = [s for s in slide.shapes if s.shape_id == element['shape_id']
                   and s.name == element['shape_name']]
        if len(matches) != 1 or not matches[0].has_text_frame:
            raise ValueError(f'{claim_id}: {role} 要素が見つかりません')
        shape = matches[0]
        if digest(shape.text) != element['text_sha256']:
            raise ValueError(f'{claim_id}: {role} の文字列ハッシュ不一致（講師編集との競合）')
        found[role] = shape
    if not {'claim', 'source'} <= found.keys() or found['claim'].text != item['claim']:
        raise ValueError(f'{claim_id}: 本文・対応表の不一致')
    for role in ('claim', 'source', 'review'):
        named = [s for s in slide.shapes if s.name == f'{role}:{claim_id}']
        if len(named) != int(role in found) or (named and named[0].shape_id != found[role].shape_id):
            raise ValueError(f'{claim_id}: {role} 要素の対応が一意ではありません')
    runs = found['source'].text_frame.paragraphs[0].runs
    if len(runs) != 1 or runs[0].hyperlink.address != item['evidence']['url']:
        raise ValueError(f'{claim_id}: 出典リンクが一致しません')
    return slide, found


def check_generated_note(deck, mapping, item):
    manifest = mapping.get('speaker_notes')
    if manifest is None:
        return None
    from .notes import check_note
    n = item['pptx']['slide_number']
    row = manifest['slides'].get(str(n))
    if not row:
        raise ValueError('ノート対応表の対象ページが見つかりません')
    check_note(deck.slides[n-1], row, item)
    return row


def evidence_for(entry):
    source = entry['evidence']
    if source.get('mode') == 'fixture':
        raise ValueError('模擬調査の根拠は部分更新に利用できません')
    required = ('source_id', 'title', 'url', 'locator', 'retrieved_at')
    if any(not isinstance(source.get(k), str) or not source[k].strip() for k in required):
        raise ValueError('新根拠の出典情報が不足しています')
    url = urlsplit(source['url'])
    if url.scheme != 'https' or not url.hostname or url.username is not None:
        raise ValueError('出典URLは認証情報のないHTTPSに限ります')
    for key in ('notes', 'contradicts'):
        values = source.get(key, [])
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
            raise ValueError(f'{key} が不正です')
    return deepcopy(source)


def slot_change(entry, old, proposed):
    """Compare a curated fact slot (same subject, relation and scope).
    
    The new record specifies the field, not the old value. Extraction is
    deliberately literal; paraphrases require lecturer review.
    """
    slot = entry.get('fact_slot')
    if slot is None:
        return None
    prefix, suffix, value = (slot[k] for k in ('prefix', 'suffix', 'value'))
    if any(not isinstance(v, str) or not v for v in (prefix, suffix, value)):
        raise ValueError('fact_slot の prefix/suffix/value は空でない文字列です')
    if proposed != prefix + value + suffix:
        raise ValueError('fact_slot と新本文が一致しません')
    if not old.startswith(prefix) or not old.endswith(suffix):
        return None
    previous = old[len(prefix):-len(suffix)]
    if not previous or len(previous) > 40 or normalize(previous) == normalize(value):
        return None
    return {'before_value': previous, 'after_value': value, 'prefix': prefix, 'suffix': suffix}


def plan(deck, mapping, updates):
    if updates.get('research_mode', 'live') != 'live':
        raise ValueError('模擬調査は部分更新に適用できません')
    if updates.get('schema_version') != 1 or updates.get('topic') != mapping['topic']:
        raise ValueError('新根拠の版・題材が一致しません')
    rows = []
    for cid, entry in updates['claims'].items():
        if cid not in mapping['claims']:
            raise ValueError(f'未知の主張ID: {cid}')
        old = mapping['claims'][cid]
        proposed = entry['claim']
        if not isinstance(proposed, str) or not proposed.strip() or len(proposed) > 120 or any(c in proposed for c in '\n\r\t'):
            raise ValueError(f'{cid}: 新本文は1行120文字以内です')
        source = evidence_for(entry)
        notes = source.get('notes', [])
        new_status, new_reason = compare_exact(proposed, dict(source, notes=notes))
        old_status, _ = compare_exact(old['claim'], dict(source, notes=notes))
        slot = slot_change(entry, old['claim'], proposed)
        # A paraphrase or missing evidence alone does not prove the old claim wrong.
        if source.get('primary') is not True or not notes or new_status != STATUSES[0]:
            state, reason = 'review', '新主張を支持する一次資料の要点が不足しています。'
        elif (entry.get('refresh_evidence') is True and old_status == STATUSES[0]
                and old['claim'] == proposed and old['verdict']['status'] == STATUSES[2]
                and source.get('mode') == 'live' and source.get('url') != old['evidence']['url']
                and source.get('operator_reviewed_claim') == proposed
                and source.get('permission_reviewed') and source.get('permission_expires')
                and re.fullmatch(r'[0-9a-f]{64}', source.get('retrieved_text_sha256',''))):
            state, reason = 'ready', '本文は変更せず、独立確認済みの新根拠と保留判定の更新を候補にします。講師が選択して適用します。'
        elif old_status == STATUSES[0] and normalize(old['claim']) == normalize(proposed):
            state, reason = 'unchanged', '新根拠でも現本文が支持されます。'
        elif slot and old_status != STATUSES[0]:
            state, reason = 'ready', '同じ事実項目の値が新しい一次資料の支持値と異なります。'
        elif old_status != STATUSES[1]:
            state, reason = 'review', '旧主張の明示的な反証がなく、誤り・陳腐化を確定できません。'
        else:
            state, reason = 'ready', '新根拠の反証例と旧主張が一致し、新主張は保存要点に一致します。'
        try:
            locate(deck, old, cid)
            check_generated_note(deck, mapping, old)
        except ValueError as error:
            state, reason = 'conflict', str(error)
        if state == 'ready' and old['pptx'].get('visual'):
            state, reason = 'review', '図表と主張の整合性を再確認する必要があります。O-2図表付き主張の自動差し替えは保留します。'
        if state == 'ready' and old['pptx'].get('execution'):
            state, reason = 'review', 'O-3実行例と主張の整合を再検証する必要があるため自動差し替えを保留します。'
        rows.append({'claim_id': cid, 'state': state, 'reason': reason,
                     'before': deepcopy(old),
                     'after': {'claim': proposed, 'evidence': source,
                               'verdict': {'status': new_status, 'reason': new_reason}},
                     'old_claim_against_old_evidence': compare_exact(old['claim'], {'notes': old['evidence'].get('notes', [])})[0],
                     'old_claim_against_new_evidence': old_status, 'fact_slot_change': slot})
    return {'schema_version': 1, 'deck_id': mapping['deck_id'], 'topic': mapping['topic'],
            'candidates': rows}


def replace_run(shape, value, url=None):
    paragraphs = shape.text_frame.paragraphs
    if len(paragraphs) != 1 or len(paragraphs[0].runs) != 1:
        raise ValueError(f'{shape.name}: 複数の段落・装飾runがあり安全に変更できません')
    run = paragraphs[0].runs[0]
    run.text = value
    if url is not None and run.hyperlink.address != url:
        run.hyperlink.address = url


def apply(deck, mapping, approved, selected):
    by_id = {r['claim_id']: r for r in approved['candidates']}
    if not selected or len(set(selected)) != len(selected):
        raise ValueError('異なる主張IDを1件以上指定してください')
    for cid in selected:
        if cid not in by_id or by_id[cid]['state'] != 'ready' or mapping['claims'][cid]['pptx'].get('visual') or mapping['claims'][cid]['pptx'].get('execution'):
            raise ValueError(f'{cid}: 適用不可（候補未承認、競合、根拠不足、または変更なし）')
    result = deepcopy(mapping)
    changed_parts = {}
    differences = []
    for cid in selected:
        row = by_id[cid]
        item = result['claims'][cid]
        slide, shapes = locate(deck, item, cid)
        prior_note = check_generated_note(deck, result, item)
        after = row['after']
        source = after['evidence']
        replace_run(shapes['claim'], after['claim'])
        replace_run(shapes['source'], f'出典　{source["title"]}　｜　{source["locator"]}', source['url'])
        if 'review' in shapes:
            warning = shapes.pop('review')
            warning._element.getparent().remove(warning._element)
            item['pptx']['elements'].pop('review')
        for role, shape in shapes.items():
            item['pptx']['elements'][role]['text_sha256'] = digest(shape.text)
        item.pop('hybrid',None)
        item.pop('grounded', None)  # prior claim/source anchors are no longer valid
        item.update(deepcopy(after))
        part = slide.part
        name = str(part.partname).lstrip('/')
        changed_parts[name] = part.blob
        folder, filename = name.rsplit('/', 1)
        changed_parts[f'{folder}/_rels/{filename}.rels'] = part.rels.xml
        if prior_note:
            from .notes import lesson_row, install, check_note
            next_note = lesson_row({'id':cid,'exercise':prior_note['exercise'],'check':prior_note['check']},
                                   item,item['pptx'],after_update=True)
            install(slide,next_note)
            result['speaker_notes']['slides'][str(item['pptx']['slide_number'])] = next_note
            check_note(slide,next_note,item)
            note_part = slide.notes_slide.part
            note_name = str(note_part.partname).lstrip('/')
            changed_parts[note_name] = note_part.blob
            note_folder,note_filename = note_name.rsplit('/',1)
            changed_parts[f'{note_folder}/_rels/{note_filename}.rels'] = note_part.rels.xml
        differences.append({'claim_id': cid, 'reason': row['reason'], 'before': row['before'],
                            'after': deepcopy(item), 'speaker_note_updated': bool(prior_note), 'review_removed': 'review' in row['before']['pptx']['elements']})
    # Other lecturer changes are retained; explicitly flag stale map entries in R-2.
    conflicts = {}
    for cid, item in result['claims'].items():
        if cid not in selected:
            try:
                locate(deck, item, cid)
                check_generated_note(deck, result, item)
            except ValueError as error:
                conflicts[cid] = str(error)
    result['manual_conflicts'] = conflicts
    return result, changed_parts, differences


def patch_archive(original, target, parts):
    """Copy all unselected package entries verbatim (uncompressed byte identity)."""
    with ZipFile(original) as src, ZipFile(target, 'w') as dst:
        if not parts.keys() <= set(src.namelist()):
            raise ValueError('対象のスライド部品が見つかりません')
        for info in src.infolist():
            dst.writestr(info, parts.get(info.filename, src.read(info.filename)))


def cli(command, argv):
    parser = ArgumentParser(description='O-1 部分更新（候補確認と適用を分離）')
    parser.add_argument('--pptx', type=Path, required=True)
    parser.add_argument('--claim-map', type=Path, required=True)
    parser.add_argument('--new-evidence', type=Path, required=True)
    if command == 'update-plan':
        parser.add_argument('--output', type=Path, required=True, help='新規候補JSON')
    else:
        parser.add_argument('--plan', type=Path, required=True)
        parser.add_argument('--claim-id', action='append', required=True)
        parser.add_argument('--output', type=Path, required=True, help='存在しない出力ディレクトリ')
    args = parser.parse_args(argv)
    try:
        mapping = read_json(args.claim_map)
        deck = open_deck(args.pptx, mapping)
        proposed = plan(deck, mapping, read_json(args.new_evidence))
        root = Path(__file__).resolve().parents[1]
        if args.output.resolve().is_relative_to(root):
            raise ValueError('部分更新の生成結果はリポジトリ外に保存してください')
        if args.output.exists():
            raise ValueError('既存の出力先を上書きしません')
        if command == 'update-plan':
            with args.output.open('x', encoding='utf-8') as stream:
                import json
                json.dump(proposed, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
            for row in proposed['candidates']:
                print(f'{row["claim_id"]}: {row["state"]} / {row["reason"]}')
            return
        if read_json(args.plan) != proposed:
            details = ' / '.join(row['reason'] for row in proposed['candidates'] if row['state'] == 'conflict')
            raise ValueError('候補作成時と現在の根拠・対応表・競合状態が異なります。候補を再確認してください。' + details)
        result, parts, differences = apply(deck, mapping, proposed, args.claim_id)
        with TemporaryDirectory(dir=args.output.parent) as tmp:
            stage = Path(tmp) / 'result'
            stage.mkdir()
            target = stage / f'{args.pptx.stem}-updated.pptx'
            patch_archive(args.pptx, target, parts)
            reopened = open_deck(target, result)
            for cid in args.claim_id:
                locate(reopened, result['claims'][cid], cid)
                check_generated_note(reopened, result, result['claims'][cid])
            write_json(stage / 'claim-map.json', result)
            write_review(stage / 'review.html', result['title'], result, coverage=True)
            from .coverage import publish
            publish(target, result, stage / "review.html")
            lines = ['# O-1 差分レポート', '']
            for change in differences:
                before, after = change['before'], change['after']
                lines += [f'## {change["claim_id"]} / スライド {before["pptx"]["slide_number"]}',
                          '', f'更新理由: {change["reason"]}', '',
                          f'- 変更前: {before["claim"]}',
                          f'- 変更後: {after["claim"]}',
                          f'- 旧出典: {before["evidence"]["title"]} / {before["evidence"]["locator"]} / {before["evidence"]["url"]}',
                          f'- 新出典: {after["evidence"]["title"]} / {after["evidence"]["locator"]} / {after["evidence"]["url"]}',
                          f'- 判定: {before["verdict"]["status"]} → {after["verdict"]["status"]}',
                          f'- 対象: ' + ', '.join(e['shape_name'] for e in before['pptx']['elements'].values()),
                          f'- 要確認表示の削除: {change["review_removed"]}', f'- 講師ノート更新: {change["speaker_note_updated"]}', '']
            (stage / 'diff.md').write_text('\n'.join(lines), encoding='utf-8')
            write_json(stage / 'diff.json', {'changes': differences, 'manual_conflicts': result['manual_conflicts'],
                                             'target_package_parts': sorted(parts)})
            if args.output.exists():
                raise ValueError('既存の出力先を上書きしません')
            stage.rename(args.output)
        print(args.output / target.name)
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(1, f'部分更新できませんでした。{error}\n')
