"""Create a deliberately erroneous old draft and evidence from a saved public record."""
from copy import deepcopy
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pjt05.core import seal, verify_record, read_json, write_json

CID = 'git-03'
OLD = 'Gitリポジトリを初期化するには「git push」コマンドを使用する。'
NEW = 'Gitリポジトリを初期化するには「git init」コマンドを使用する。'


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=True)
    record = read_json(ROOT / 'evidence/replay/git-research.json')
    verify_record(record)
    if 'integrity' not in record:
        raise ValueError('未検証の記録からデモ用判定を作成できません')
    i = next(i for i, c in enumerate(record['cards']) if c['id'] == CID)
    old_source = record['sources']['push']
    for card in (record['cards'][i], record['generated_draft']['cards'][i]):
        card.update(claim=OLD, source_id='push')
    record['generated_draft']['checks'][i].update(
        claim=OLD, source_id='push', url=old_source['url'], locator=old_source['locator'],
        status='支持されない', reason='保存済みgit-pushの要点はリモート参照の更新を説明し、初期化ではありません。')
    source = deepcopy(record['sources']['book'])
    assert NEW in source['notes']
    source.update(source_id='book')
    seal(record)
    write_json(directory / 'old-research.json', record)
    write_json(directory / 'new-evidence.json', {'schema_version': 1, 'topic': 'git',
        'claims': {CID: {'claim': NEW, 'evidence': source, 'fact_slot': {
            'prefix': 'Gitリポジトリを初期化するには「', 'suffix': '」コマンドを使用する。', 'value': 'git init'}}}})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    if args.directory.resolve().is_relative_to(ROOT):
        parser.error('検証用生成物はリポジトリ外へ保存してください')
    prepare(args.directory)
