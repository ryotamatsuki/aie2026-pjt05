from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter
import sys
from pptx import Presentation

from .core import (TOPICS, build_claim_map, draft_from_record, load_topic,
                   read_json, reports, validate_record, write_json)
from .live import Gemini, refresh_sources
from .review import write_review
from .slides import render_deck
from .visuals import load_visuals, select_visuals


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'reference':
        from .reference import cli
        return cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == 'compare':
        from .compare import cli
        return cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == 'workflow':
        from .workflow import cli
        return cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == 'research':
        from .research import cli
        return cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == 'layout-check':
        from .layout import cli
        return cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] in ('english-version', 'verify-english'):
        from .english import cli
        return cli(sys.argv[1],sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] in ('update-plan', 'update-apply'):
        from .update import cli
        return cli(sys.argv[1], sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == 'verify-execution':
        from .execution import cli
        return cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == 'verify-notes':
        from .notes import cli
        return cli(sys.argv[2:])
    root = Path(__file__).resolve().parents[1]
    parser = ArgumentParser(description='調査記録を使って講義スライドを生成')
    parser.add_argument('topic', choices=TOPICS)
    parser.add_argument('--catalog', type=Path, default=root / 'topics')
    parser.add_argument('--record', type=Path, help='保存済みの調査記録から再生成')
    parser.add_argument('--output', type=Path, required=True)
    templates = parser.add_mutually_exclusive_group(required=True)
    templates.add_argument('--template', type=Path, help='リポジトリ外のコース配布PPTX')
    templates.add_argument('--public-demo', action='store_true', help='配布テンプレートを使わない動作確認')
    parser.add_argument('--no-visuals', action='store_true', help='O-2の追加図表を生成せず従来レイアウトで出力')
    parser.add_argument('--visual-catalog', type=Path, default=root / 'topics' / 'visuals.json')
    parser.add_argument('--execution-examples', action='store_true', help='O-3の編集可能な承認済み実行例を追加（実行しない）')
    parser.add_argument('--verify-execution', action='store_true', help='O-3実行例を追加し、隔離環境で検証')
    parser.add_argument('--speaker-notes', action='store_true', help='O-4の編集可能な講師ノートを全ページに追加')
    models = parser.add_mutually_exclusive_group()
    models.add_argument('--model', help='本文と照合に使う Gemini のモデルID')
    models.add_argument('--grounded-model', help='保存本文を根拠選定・意味照合の二段階で再判定する Gemini モデルID')
    models.add_argument('--hybrid-model', help='保存本文を単段＋要素別根拠照合で再判定する Gemini モデルID')
    parser.add_argument('--refresh', action='store_true', help='公式資料を再取得して調査記録を更新')
    parser.add_argument('--max-llm-calls', type=int, default=50)
    parser.add_argument('--recheck', action='store_true', help='保存本文を現在の意味照合で再判定（承認済み対訳とは別版）')
    args = parser.parse_args()
    if (args.grounded_model or args.hybrid_model) and (not args.record or args.refresh or args.recheck):
        parser.error('--grounded-model / --hybrid-model は --record 専用です。--refresh / --recheck と併用できません')
    if args.recheck and (not args.record or args.model):
        parser.error('--recheck は --record と併用し、APIは使用しません')
    if args.refresh and (not args.model or args.record):
        parser.error('--refresh は --model と併用し、--record とは併用しません')
    if args.max_llm_calls < 1:
        parser.error('--max-llm-calls は１以上です')
    if args.template and args.template.resolve().is_relative_to(root):
        parser.error('配布テンプレートはリポジトリ外に置いてください')
    if args.output.resolve().is_relative_to(root) and args.template:
        parser.error('配布テンプレートでの生成結果はリポジトリ外に出力してください')
    start = perf_counter()
    try:
        record = read_json(args.record) if args.record else load_topic(args.catalog, args.topic)
        validate_record(record, args.topic)
        llm = Gemini(args.model, args.max_llm_calls) if args.model else None
        if args.refresh:
            refresh_sources(record, llm)
        cards, checks = draft_from_record(record, llm)
        from .core import SEMANTIC_POLICY, check_cards
        if args.hybrid_model:
            from . import hybrid, grounded
            llm = Gemini(args.hybrid_model, args.max_llm_calls)
            checks = hybrid.run(cards,record,llm)
            record['grounded_policy'] = grounded.POLICY
            record['hybrid_policy'] = hybrid.POLICY
        elif args.grounded_model:
            record.pop('hybrid_policy',None)
            from .grounded import POLICY, run
            llm = Gemini(args.grounded_model, args.max_llm_calls)
            checks = run(cards, record, llm)
            record['grounded_policy'] = POLICY
        elif args.model or args.recheck:
            record.pop('grounded_policy', None)
            record.pop('hybrid_policy', None)
        if args.recheck:
            checks = check_cards(cards, record)
            record['generated_draft'] = {'cards': cards, 'checks': checks, 'model': 'offline-semantic'}
        if llm is not None or args.recheck or 'generated_draft' not in record:
            record['semantic_policy'] = SEMANTIC_POLICY
        if llm is not None:
            record['generated_draft'] = {'cards': cards, 'checks': checks, 'model': llm.model}
        from .core import seal
        if args.record and 'integrity' not in record and not llm and not args.recheck:
            checks = [dict(c, status='確認できない', reason='旧記録・未検証。保存された判定は無効です。') for c in checks]
            record['generated_draft'] = {'cards': cards, 'checks': checks, 'model': 'unverified'}
        seal(record)
        specs = {} if args.no_visuals else load_visuals(args.visual_catalog, args.topic)
        visuals, visual_decisions = select_visuals(record, cards, checks, specs)
        examples = {}
        if args.execution_examples or args.verify_execution:
            from .execution import select_examples
            examples = select_examples(record,cards,checks)
            if set(examples) & set(visuals):
                raise ValueError('O-2図表とO-3実行例の配置が競合しています')
        args.output.mkdir(parents=True, exist_ok=True)
        stem = args.topic
        target = args.output / f'{stem}.pptx'
        temp = args.output / f'{stem}.working.pptx'
        try:
            notes_manifest = {} if args.speaker_notes else None
            locations = render_deck(record, cards, checks, args.template, temp, visuals, examples, notes_manifest)
            claim_map = build_claim_map(record, cards, checks, locations)
            claim_map['deck_id'] = Presentation(temp).core_properties.identifier
            claim_map['title'] = record['title']
            if notes_manifest is not None:
                claim_map['speaker_notes'] = notes_manifest
            from .baseline import capture
            claim_map["generated_baseline"] = capture(temp)
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
        reports(args.output, stem, record, checks)
        write_json(args.output / f'{stem}-claim-map.json', claim_map)
        write_json(args.output / f'{stem}-visual-report.json', {
            'topic': stem, 'schema_version': 1, 'enabled': not args.no_visuals,
            'decisions': visual_decisions, 'visuals': {cid: item['pptx']['visual']
                for cid, item in claim_map['claims'].items() if 'visual' in item['pptx']}})
        execution_report = None
        if args.verify_execution:
            from .execution import verify
            execution_report = verify(target,claim_map)
            write_json(args.output / f'{stem}-execution-report.json',execution_report)
        notes_report = None
        if args.speaker_notes:
            from .notes import verify as verify_notes
            notes_report = verify_notes(target, claim_map)
            write_json(args.output / f'{stem}-notes-report.json', notes_report)
        write_review(args.output / f'{stem}-review.html', record['title'], claim_map, execution_report, notes_report, coverage=True)
        from .coverage import publish
        publish(target, claim_map, args.output / f"{stem}-review.html", execution_report=execution_report, notes_report=notes_report)
        write_json(args.output / f'{stem}-research.json', record)
        write_json(args.output / f'{stem}-run.json', {
            'topic': stem, 'mode': 'gemini-hybrid' if args.hybrid_model else 'gemini-grounded' if args.grounded_model else 'gemini' if llm else 'replay' if args.record else 'offline',
            'model': llm.model if llm else record.get('generated_draft', {}).get('model'),
            'template': 'course' if args.template else 'public-demo',
            'source_mode': 'live' if args.refresh else 'saved-record',
            'slides': len(cards) + 3, 'claims_checked': len(checks),
            'visuals_generated': len(visuals), 'visuals_skipped': sum(d['state']=='skipped' for d in visual_decisions),
            'execution_examples': len(examples),
            'execution_results': execution_report['counts'] if execution_report else None,
            'speaker_notes': notes_report['counts'] if notes_report else None,
            'seconds': round(perf_counter() - start, 3),
            'api_calls': llm.calls if llm else 0,
            'tokens': llm.usage if llm else {},
            'api_cost_usd': None if llm else 0,
        })
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.exit(1, f'生成できませんでした。{error}\n')
    print(target)
    if notes_report and notes_report['counts']['conflict']:
        return 2
    if execution_report and (execution_report['counts']['passed']==0 or any(execution_report['counts'][s] for s in ('failed','blocked','unavailable'))):
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
