"""Reproduce the four visual defects on each of the two recorded lecture decks."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import sys

from pptx import Presentation
from pptx.util import Pt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pjt05 import coverage, layout


def seed(source, destination, topic):
    presentation = Presentation(source)
    rows = []
    indices = Random('pjt05-r1-' + topic).sample(range(3, 27), 4)
    for index, kind in zip(indices, ('overflow', 'overlap', 'blank_space', 'template_deviation'), strict=True):
        slide = presentation.slides[index]
        items = layout.text_shapes(slide)
        claim = next(s for s in items.values() if s.name.startswith('claim:'))
        if kind == 'overflow':
            shape = claim
            shape.width = Pt(105)
            shape.text_frame.paragraphs[0].runs[0].font.size = Pt(38)
        elif kind == 'overlap':
            shape = claim
            shape.top = Pt(65)
        elif kind == 'blank_space':
            shape = next(s for s in items.values() if s.name.startswith('source:'))
            shape.top -= Pt(68)
        else:
            shape = claim
            shape.left += Pt(30)
        rows.append({'slide': index + 1, 'kind': kind, 'shape_id': shape.shape_id, 'shape': shape.name})
    presentation.save(destination)
    return rows


def content(presentation):
    fragments = []
    for slide in presentation.slides:
        fragments.extend(coverage.fragments(slide.shapes))
        if slide.has_notes_slide:
            fragments.extend(coverage.fragments(slide.notes_slide.shapes, 'notes/'))
    return fragments


def verify(clean, output, topic):
    source = clean / f'{topic}.pptx'
    work = output / topic
    work.mkdir(parents=True, exist_ok=True)
    modified = work / f'{topic}-seeded.pptx'
    expected = seed(source, modified, topic)
    original_bytes = sha256(modified.read_bytes()).hexdigest()
    report = layout.run(modified, work / 'auto', source, repair=True)
    found = {(row['slide'], row['kind'], shape) for row in report['before'] for shape in row['shape_ids']}
    missing = [row for row in expected if (row['slide'], row['kind'], row['shape_id']) not in found]
    repaired = work / 'auto' / 'repaired.pptx'
    if missing or not report['repair_saved'] or report['remaining']:
        raise ValueError(json.dumps({'missing': missing, 'remaining': report['remaining'],
                                     'repair_saved': report['repair_saved']}, ensure_ascii=False))
    assert {r['slide'] for r in report['before']} == {r['slide'] for r in expected}
    assert all(p['changed_pixel_fraction_after'] == 0 for p in report['pages'])
    for image in (work / 'auto' / 'after').glob('slide-*.png'):
        assert image.read_bytes() == (work / 'auto' / 'reference' / image.name).read_bytes()
    assert sha256(modified.read_bytes()).hexdigest() == original_bytes
    assert content(Presentation(source)) == content(Presentation(repaired))
    return {'slides': report['slides'], 'seeded': expected, 'findings': dict(Counter(r['kind'] for r in report['before'])),
            'repair_count': len(report['repairs']), 'remaining': len(report['remaining']),
            'source_unchanged': True, 'slide_content_and_notes_preserved': True,
            'raster_matches_reference_on_all_slides': True, 'machine_seconds': report['seconds']}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--clean', required=True, type=Path, help='同一の保存記録・設定から生成し目視確認したPPTXのディレクトリ')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    report = {topic: verify(args.clean, args.output, topic) for topic in ('git', 'agents')}
    (args.output / 'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
