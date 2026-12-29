from __future__ import annotations

import json
from pathlib import Path
import re
from hashlib import sha256
from .semantic import judge, VERSION

SEMANTIC_POLICY = VERSION + ":indexed-model-v1"


STATUSES = ('支持される', '支持されない', '確認できない')
TOPICS = ('git', 'agents')


VERDICT_SCHEMA = {
    'type': 'object', 'required': ['status', 'reason', 'note_index'],
    'properties': {'status': {'type': 'string', 'enum': list(STATUSES)},
                   'reason': {'type': 'string'}, 'note_index': {'type': 'integer'}},
}


def response_rows(key: str, properties: dict, count: int) -> dict:
    item = {'type': 'object', 'required': list(properties), 'properties': properties}
    return {'type': 'object', 'required': [key], 'properties': {
        key: {'type': 'array', 'items': item, 'minItems': count, 'maxItems': count},
    }}


def read_json(path: Path):
    with path.open(encoding='utf-8') as stream:
        return json.load(stream)


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def load_topic(directory: Path, topic: str) -> dict:
    if topic not in TOPICS:
        raise ValueError(f'未対応の題材: {topic}')
    catalog = read_json(directory / 'sources.json')
    lines = (directory / f'{topic}.txt').read_text(encoding='utf-8').splitlines()
    slides = []
    unit = ''
    for line in lines[3:]:
        if line.startswith('# '):
            unit = line[2:]
            continue
        if not line:
            continue
        title, source, claim, exercise, check = line.split('|')
        slides.append({
            'id': f'{topic}-{len(slides) + 1:02d}',
            'section': unit, 'title': title, 'source_id': source,
            'claim': claim, 'exercise': exercise, 'check': check,
        })
    if len(slides) != 27 or any(not card['section'] for card in slides):
        raise ValueError('構成は27枚の内容カードと導入・まとめで計30枚です')
    used_sources = {}
    for card in slides:
        key = card['source_id']
        title, url, locator = catalog['sources'][key]
        if key not in used_sources:
            used_sources[key] = {
                'title': title, 'url': url, 'locator': locator, 'primary': True,
                'retrieved_at': catalog['captured_at'], 'notes': [],
            }
        used_sources[key]['notes'].append(card['claim'])
    return {
        'schema_version': 1, 'topic': topic, 'title': lines[0][2:],
        'audience': lines[1][1:], 'objectives': lines[2][1:],
        'capture_method': catalog['capture_method'],
        'cards': slides, 'sources': used_sources,
    }


def validate_record(record: dict, topic: str) -> None:
    verify_record(record)
    if record.get('schema_version') != 1 or record.get('topic') != topic:
        raise ValueError('調査記録の版または題材が一致しません')
    cards = record['cards']
    ids = {card['id'] for card in cards}
    if len(cards) != 27 or len(ids) != 27:
        raise ValueError('調査記録には異なるIDの内容カード27件が必要です')
    for card in cards:
        for key in ('id', 'section', 'title', 'claim', 'exercise', 'check', 'source_id'):
            if not isinstance(card.get(key), str) or not card[key].strip():
                raise ValueError(f'カードの必須項目が空です: {key}')
        card_source = record['sources'].get(card['source_id'])
        if not card_source or not card_source['notes']:
            raise ValueError(f'参照先に根拠要点がありません: {card["id"]}')
    for source in record['sources'].values():
        if not source['url'].startswith('https://') or not source['retrieved_at']:
            raise ValueError('出典URLまたは取得日時が不正です')


def normalize(text: str) -> str:
    # Keep command boundaries, case, flags, quoted arguments and full-width variants.
    return text.strip().removesuffix('。')


def compare_exact(claim: str, source: dict) -> tuple[str, str]:
    assertion = normalize(claim)
    if any(assertion == normalize(note) for note in source['notes']):
        return STATUSES[0], '保存した出典要点と一致しました。'
    if any(assertion == normalize(note) for note in source.get('contradicts', [])):
        return STATUSES[1], '保存した反証例と一致しました。元資料の対象範囲と比較してください。'
    return STATUSES[2], '保存した要点だけでは一致・不一致を確定できません。'


def corrupted_command(claim, source):
    # A model cannot override loss of a Git command separator.
    for note in source.get('notes', []):
        for command in re.findall(r'\bgit ([a-z]+)', note, flags=re.ASCII):
            if re.search(r'\bgit' + re.escape(command) + r'\b', claim, flags=re.ASCII | re.I):
                return True
    return False


def valid_model_verdict(result, source):
    index = result.get('note_index')
    status, reason = result.get('status'), result.get('reason')
    return (status in STATUSES and isinstance(reason, str) and bool(reason.strip())
            and type(index) is int and (index == 0 if status == STATUSES[2]
                                        else 1 <= index <= len(source.get('notes', []))))


def indexed_notes(source):
    return [{'index': i, 'note': note} for i, note in enumerate(source.get('notes', []), 1)]


def check_card(card: dict, record: dict, llm=None) -> dict:
    source = record['sources'].get(card['source_id'])
    decision = None
    selected = None
    model_used = False
    if source is None:
        status, reason = STATUSES[2], '指定された出典IDが記録にありません。'
    else:
        decision = judge(card['claim'], source)
        status, reason = (decision.status, decision.reason)
        if decision.method == 'literal':
            status, reason = compare_exact(card['claim'], source)
        elif decision.note_index is not None:
            reason = f'要点{decision.note_index}：{reason}'
        selected = decision.note_index
        if llm is not None and decision.status != STATUSES[1] and decision.method not in ('conflict','injection') and not corrupted_command(card['claim'], source):
            model_used = True
            result = llm.ask(
                '引用可能な根拠要点だけから主張を判定してください。要点にない情報は'
                '確認できないと判定してください。対象、単位、時期の差を確認してください。'
                '単一の根拠要点番号note_indexを示し、情報不足なら0とする。JSONのキーは status、reason、note_index。status は 支持される、支持されない、'
                '確認できない のいずれか。reason は70字以内。原文引用は禁止です。',
                {'claim': card['claim'], 'evidence_notes': indexed_notes(source)},
                schema=VERDICT_SCHEMA,
            )
            if valid_model_verdict(result, source):
                status, reason = result['status'], result['reason'][:180]
                selected = result['note_index'] or None
                if selected:
                    reason = f'要点{selected}（モデル判定）：{reason}'
            else:
                status, reason = STATUSES[2], '自動照合の結果が不正なため、講師の確認が必要です。'
    if status == STATUSES[2]:
        selected = None
    if source and corrupted_command(card['claim'], source):
        status, reason = STATUSES[2], 'Gitコマンドの区切りを確認してください。'
        selected = None
    return {
        'claim_id': card['id'], 'slide': card['slide'], 'claim': card['claim'],
        'source_id': card['source_id'], 'status': status, 'reason': reason,
        'url': source['url'] if source else None,
        'locator': source['locator'] if source else None,
        'matched_note_index': selected,
        'method': 'model' if model_used else decision.method if decision else 'unknown',
    }


def check_cards(cards: list[dict], record: dict, llm=None) -> list[dict]:
    checks = [check_card(card, record) for card in cards]
    if llm is None:
        return checks

    batch_size = 8
    for start in range(0, len(cards), batch_size):
        batch = [card for card, check in zip(cards[start:start + batch_size], checks[start:start + batch_size])
                 if card['source_id'] in record['sources'] and check['status'] != STATUSES[1]
                 and check['method'] not in ('conflict','injection')
                 and not corrupted_command(card['claim'], record['sources'][card['source_id']])]
        if not batch:
            continue
        result = llm.ask(
            '各主張を対応する根拠要点だけで個別に判定してください。'
            '支持される、支持されない、確認できないの三値を使い、別の主張の根拠は混ぜないでください。'
            '根拠にない情報は確認できないと判定してください。原文引用は禁止です。要点番号note_index（情報不足は0）を必ず付けてください。'
            'JSON形式は {"checks":[{"id":"入力ID","status":"判定","reason":"70字以内の判定根拠","note_index":1}]} です。',
            [{'id': card['id'], 'claim': card['claim'],
              'evidence_notes': indexed_notes(record['sources'][card['source_id']])} for card in batch],
            schema=response_rows('checks', {'id': {'type': 'string'}, **VERDICT_SCHEMA['properties']}, len(batch)),
        )
        entries = result.get('checks')
        if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
            entries = []
        by_id = {entry.get('id'): entry for entry in entries if isinstance(entry.get('id'), str)}
        valid_ids = len(entries) == len(batch) and set(by_id) == {card['id'] for card in batch}
        for check in checks[start:start + batch_size]:
            if check['claim_id'] not in {card['id'] for card in batch}:
                continue
            match = by_id.get(check['claim_id'], {}) if valid_ids else {}
            reason = match.get('reason')
            if valid_model_verdict(match, record['sources'][check['source_id']]):
                index = match['note_index'] or None
                check.update(status=match['status'], reason=(f'要点{index}（モデル判定）：' if index else '')+reason[:180], matched_note_index=index, method='model')
            else:
                check.update(status=STATUSES[2], reason='自動照合の結果が不正なため、講師の確認が必要です。', matched_note_index=None, method='invalid-model')
    return checks


def plan_cards(record: dict) -> list[dict]:
    return [dict(card, slide=index) for index, card in enumerate(record['cards'], start=3)]


def compose_cards(cards: list[dict], llm) -> list[dict]:
    if llm is None:
        return cards
    sections = {}
    for card in cards:
        sections.setdefault(card['section'], []).append(card)
    result = []
    for values in sections.values():
        proposals = llm.ask(
            '講義構成の順序とIDを保ち、各claimを自然で簡潔な日本語に整えてください。'
            '追加の事実、数値、例、出典を導入しないでください。JSONは'
            '{"cards":[{"id":"入力のID","claim":"80字程度の本文"}]}です。',
            [{'id': card['id'], 'claim': card['claim']} for card in values],
            schema=response_rows('cards', {'id': {'type': 'string'}, 'claim': {'type': 'string'}}, len(values)),
        ).get('cards')
        if not isinstance(proposals, list) or [p.get('id') for p in proposals] != [v['id'] for v in values]:
            raise ValueError('LLMの本文が指定の枚数・順序と一致しません')
        for card, proposal in zip(values, proposals, strict=True):
            claim = proposal.get('claim')
            if not isinstance(claim, str) or not claim.strip() or len(claim) > 120 or '\n' in claim:
                raise ValueError(f'LLMの本文が不正です: {card["id"]}')
            result.append(dict(card, claim=claim))
    return result


CHECK_POLICY = 'p0-v1:literal-commands:three-way:batch8'


def digest(record):
    data = {k: v for k, v in record.items() if k != 'integrity'}
    blob = json.dumps([CHECK_POLICY, data], ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)
    return sha256(blob.encode('utf-8')).hexdigest()


def seal(record):
    """Call only after fresh checks or a reviewed fixture migration."""
    record['integrity'] = {'policy': CHECK_POLICY, 'sha256': digest(record)}


def verify_record(record):
    if 'hybrid_policy' in record:
        from .hybrid import POLICY
        if record['hybrid_policy'] != POLICY or 'grounded_policy' not in record:
            raise ValueError('ハイブリッド方式の版が一致しません')
    if 'grounded_policy' in record:
        from .grounded import POLICY
        if record['grounded_policy'] != POLICY or 'integrity' not in record:
            raise ValueError('根拠特定方式の版または検証記録が不正です')
    if 'semantic_policy' in record and record['semantic_policy'] != SEMANTIC_POLICY:
        raise ValueError('意味照合ルール版が一致しません。再照合してください。')
    if 'integrity' in record and record['integrity'] != {'policy': CHECK_POLICY, 'sha256': digest(record)}:
        raise ValueError('調査記録の根拠・版・判定設定または内容が一致しません。原本から再生成してください。')


def draft_from_record(record: dict, llm=None) -> tuple[list[dict], list[dict]]:
    """Restore a saved draft without network calls, or generate a new draft."""
    verify_record(record)
    planned = plan_cards(record)
    saved = record.get('generated_draft')
    if llm is not None or saved is None:
        cards = compose_cards(planned, llm)
        return cards, check_cards(cards, record, llm)

    cards, checks = saved['cards'], saved['checks']
    if len(cards) != len(planned) or len(checks) != len(planned):
        raise ValueError('保存済みの下書き・照合結果の件数が一致しません')
    for plan, card, check in zip(planned, cards, checks, strict=True):
        if any(card.get(key) != plan[key] for key in plan if key != 'claim'):
            raise ValueError(f'保存済みの下書きが構成と一致しません: {plan["id"]}')
        source = record['sources'][plan['source_id']]
        if (
            not isinstance(card.get('claim'), str) or not card['claim'].strip()
            or check.get('claim_id') != card['id'] or check.get('claim') != card['claim']
            or check.get('slide') != card['slide'] or check.get('source_id') != card['source_id']
            or check.get('url') != source['url'] or check.get('locator') != source['locator']
            or check.get('status') not in STATUSES or not str(check.get('reason', '')).strip()
        ):
            raise ValueError(f'保存済みの照合結果が下書き・出典と一致しません: {plan["id"]}')
        if 'grounded_policy' in record:
            from .grounded import validate_saved
            validate_saved(card, record, check)
        if 'hybrid_policy' in record:
            from .hybrid import validate_saved as validate_hybrid
            validate_hybrid(card, record, check)
    if 'integrity' not in record:
        checks = [dict(c, status=STATUSES[2], reason='旧記録・未検証。保存された判定は無効です。') for c in checks]
    return cards, checks


def reports(output: Path, topic: str, record: dict, checks: list[dict]) -> None:
    bibliography = [
        dict(source_id=key, **{k: value[k] for k in ('title', 'url', 'locator', 'retrieved_at', 'primary')})
        for key, value in record['sources'].items()
    ]
    for entry in bibliography:
        refresh = record['sources'][entry['source_id']].get('refresh_status')
        if refresh:
            entry['refresh_status'] = refresh
    write_json(output / f'{topic}-sources.json', bibliography)
    write_json(output / f'{topic}-factcheck.json', {
        'claims': checks,
        'distribution_ready': False,
        'rendered_review': f'{topic}-coverage.json',
        'needs_review': [c for c in checks if c['status'] != STATUSES[0]],
    })

def build_claim_map(record: dict, cards: list[dict], checks: list[dict], locations: list[dict]) -> dict:
    claims = {}
    for card, check, location in zip(cards, checks, locations, strict=True):
        source_id = card['source_id']
        if (
            check['claim_id'] != card['id'] or check['source_id'] != source_id
            or check['claim'] != card['claim'] or check['slide'] != location['slide_number']
        ):
            raise ValueError(f'主張、照合結果、PPTXの位置が一致しません: {card["id"]}')
        source = record['sources'][source_id]
        claims[card['id']] = {
            'slide_title': card['title'],
            'claim': card['claim'],
            'evidence': {
                'source_id': source_id,
                **{field: source[field] for field in ('title', 'url', 'locator', 'retrieved_at')},
                'retrieved_text_sha256': source.get('retrieved_text_sha256'),
                'notes': source['notes'], 'primary': source['primary'],
            },
            'verdict': {'status': check['status'], 'reason': check['reason']},
            'pptx': location,
        }
        if 'grounded' in check:
            claims[card['id']]['grounded'] = check['grounded']
        if 'hybrid' in check:
            claims[card['id']]['hybrid'] = check['hybrid']
    return {'schema_version': 1, 'topic': record['topic'], 'claims': claims}
