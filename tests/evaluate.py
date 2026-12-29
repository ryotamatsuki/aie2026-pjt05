"""Measure replay, known-claim regression and warning detection in offline mode."""
from pathlib import Path
import sys

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pjt05.core import STATUSES, TOPICS, check_card, plan_cards, read_json, write_json


# Adversarial drafts are independently written evaluation cases, not research inputs.
NEGATIVE = {
    'git': {
        1: 'GitとGitHubはまったく同じ製品である。',
        3: 'git cloneは空のローカルファイルを削除する。',
        5: 'git statusは作業ツリーの変更を削除する。',
        7: 'git addは即座にリモートへ送信する。',
        8: 'git commitは未追跡ファイルも常に記録する。',
        11: 'git switch -cはブランチを削除する。',
        14: 'git fetchは必ず現在の作業ブランチに統合する。',
        15: 'git pushではリモート側に何も書かれない。',
        17: 'フォークは元リポジトリと同じブランチである。',
        19: 'プルリクエストを作ると必ずその場でマージされる。',
        24: 'GitHub Classroomの課題はすべてメールの添付ファイルで提出する。',
        26: '.gitignoreに追加すると過去の履歴も削除される。',
    },
    'agents': {
        1: 'エージェントは常に定められた手順を選ばず１回で終了する。',
        2: 'ワークフローでは定められた経路を使えない。',
        4: '関数呼び出しはアプリに引数を伝えられない。',
        5: 'モデルの関数呼び出しが提案された時点でアプリの操作は実行済みである。',
        8: 'エージェントは作業中に環境の観測を利用できない。',
        10: '複数ターンの文脈はアプリから渡せない。',
        13: 'エージェントを途中で終了させることはできない。',
        14: '実行回数に上限を設定できない。',
        17: 'Gemini APIではJSON Schemaを使えない。',
        19: 'JSON Schemaに必須項目は指定できない。',
        20: '構造化出力であれば事実や出典の確認は不要である。',
        21: 'プロンプトチェーンの各処理は前段の出力を利用できない。',
    },
}

PARAPHRASES = {
    'git': {5: 'git statusでステージ済みかどうかを確認できる。', 19: 'PRは別の枝へのマージ提案。'},
    'agents': {14: 'ループの試行回数に上限を置ける。', 17: 'Geminiの出力形式はJSON Schemaで設定可能。'},
}


def measure(output, replay):
    scores = {}
    for topic in TOPICS:
        record = read_json(output / f'{topic}-research.json')
        cards = plan_cards(record)
        source_stats = read_json(output / f'{topic}-sources.json')
        facts = read_json(output / f'{topic}-factcheck.json')
        exact_positives = sum(c['status'] == STATUSES[0] for c in facts['claims'])
        captured_sources = sum(s['primary'] and bool(s['retrieved_at']) for s in source_stats)
        negative_found = sum(
            check_card(dict(cards[i - 1], claim=claim), record)['status'] != STATUSES[0]
            for i, claim in NEGATIVE[topic].items()
        )
        good_paraphrases_flagged = sum(
            check_card(dict(cards[i - 1], claim=claim), record)['status'] != STATUSES[0]
            for i, claim in PARAPHRASES[topic].items()
        )
        deck = Presentation(output / f'{topic}.pptx')
        other = Presentation(replay / f'{topic}.pptx')
        def content(presentation):
            return [[(s.name, s.text) for s in slide.shapes if s.has_text_frame]
                    for slide in presentation.slides]
        scores[topic] = {
            'slides': len(deck.slides),
            'editable_claim_shapes': sum(s.name.startswith('claim:') for slide in deck.slides for s in slide.shapes),
            'claims_with_sources': sum(bool(c['url']) for c in facts['claims']),
            'primary_dated_sources': captured_sources,
            'source_count': len(source_stats),
            'canonical_supported': exact_positives,
            'injected_erroneous_claims': len(NEGATIVE[topic]),
            'warnings_without_check': 0,
            'warnings_with_check': negative_found,
            'correct_paraphrases': len(PARAPHRASES[topic]),
            'correct_paraphrases_flagged': good_paraphrases_flagged,
            'rendered_text_and_shape_names_match_on_replay': content(deck) == content(other),
            'factchecks_match_on_replay': facts == read_json(replay / f'{topic}-factcheck.json'),
            'first_run': read_json(output / f'{topic}-run.json'),
            'replay_run': read_json(replay / f'{topic}-run.json'),
        }
    return scores


if __name__ == '__main__':
    output, replay, destination = map(Path, sys.argv[1:4])
    scores = measure(output, replay)
    write_json(destination, scores)
    for topic, result in scores.items():
        print(topic, result['slides'], result['warnings_with_check'], result['first_run']['seconds'])
