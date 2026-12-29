"""Run the complete offline O-1 demo, including simulated lecturer edits."""
from pathlib import Path
from argparse import ArgumentParser
from hashlib import sha256
from zipfile import ZipFile
import subprocess
import sys

from pptx import Presentation
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pjt05.core import read_json, write_json
from scripts.prepare_o1_demo import CID, OLD, NEW, prepare


def run(*args):
    subprocess.run([sys.executable, '-m', 'pjt05', *map(str, args)], cwd=ROOT, check=True)


def verify(directory, template):
    directory = directory.resolve()
    if directory.exists() or directory.is_relative_to(ROOT):
        raise ValueError('リポジトリ外の存在しないディレクトリを使用してください')
    prepare(directory)
    before = directory / 'before'
    after = directory / 'after'
    option = ['--template', template.resolve()] if template else ['--public-demo']
    run('git', '--record', directory / 'old-research.json', *option, '--output', before)
    pptx = before / 'git.pptx'
    deck = Presentation(pptx)
    for i in (4, 8):
        shape = deck.slides[i].shapes.add_textbox(Inches(1), Inches(7.12), Inches(5), Inches(.24))
        shape.text = f'講師の追記（検証用）: スライド{i+1}'
        shape.name = f'lecturer-note-{i+1}'
        shape.text_frame.paragraphs[0].runs[0].font.size = Pt(10)
    deck.save(pptx)
    start_hash = sha256(pptx.read_bytes()).hexdigest()
    common = ('--pptx', pptx, '--claim-map', before / 'git-claim-map.json',
              '--new-evidence', directory / 'new-evidence.json')
    run('update-plan', *common, '--output', directory / 'plan.json')
    assert sha256(pptx.read_bytes()).hexdigest() == start_hash
    run('update-apply', *common, '--plan', directory / 'plan.json', '--claim-id', CID, '--output', after)
    updated = after / 'git-updated.pptx'
    original, final = Presentation(pptx), Presentation(updated)
    assert len(original.slides) == len(final.slides) == 30
    assert [s.slide_id for s in original.slides] == [s.slide_id for s in final.slides]
    old = {s.name:s for s in original.slides[4].shapes}
    new = {s.name:s for s in final.slides[4].shapes}
    assert old['claim:'+CID].text == OLD and new['claim:'+CID].text == NEW
    assert 'review:'+CID in old and 'review:'+CID not in new
    unchanged = 0
    for name, shape in old.items():
        if name not in ('claim:'+CID, 'source:'+CID, 'review:'+CID):
            assert shape._element.xml == new[name]._element.xml
            unchanged += 1
    with ZipFile(pptx) as a, ZipFile(updated) as b:
        assert set(a.namelist()) == set(b.namelist())
        changed = sorted(n for n in a.namelist() if a.read(n) != b.read(n))
        assert set(changed) == {'ppt/slides/slide5.xml', 'ppt/slides/_rels/slide5.xml.rels'}
        total = len(a.namelist())
    m1 = read_json(before / 'git-claim-map.json')
    m2 = read_json(after / 'claim-map.json')
    for cid, item in m1['claims'].items():
        if cid != CID:
            assert item == m2['claims'][cid]
    assert m2['claims'][CID]['verdict']['status'] == '支持される'
    assert sha256(pptx.read_bytes()).hexdigest() == start_hash
    result = {'mode': 'saved-record replay; no new API calls', 'template': 'course' if template else 'public-demo',
              'intentional_error': True, 'claim_id': CID, 'slide_number': 5,
              'slides': len(final.slides), 'unchanged_other_slides': 29,
              'unchanged_other_claims': len(m1['claims']) - 1,
              'unchanged_target_slide_other_shapes': unchanged,
              'package_entries': total, 'unchanged_package_entries': total-len(changed),
              'changed_package_entries': changed, 'lecturer_notes_preserved': ['lecturer-note-5', 'lecturer-note-9'],
              'original_unchanged': True, 'before_claim': OLD, 'after_claim': NEW,
              'before_source': old['source:'+CID].text, 'after_source': new['source:'+CID].text,
              'before_review': old['review:'+CID].text, 'after_review': 'removed',
              'before_sha256': start_hash, 'after_sha256': sha256(updated.read_bytes()).hexdigest(),
              'before_status': m1['claims'][CID]['verdict']['status'], 'after_status': m2['claims'][CID]['verdict']['status']}
    write_json(directory / 'verification.json', result)
    print(result)


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('directory', type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--template', type=Path)
    group.add_argument('--public-demo', action='store_true')
    args = parser.parse_args()
    verify(args.directory, args.template)
