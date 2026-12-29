from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from pptx import Presentation
from pptx.util import Inches
from pjt05.core import read_json, write_json
from scripts.prepare_o1_demo import CID, OLD, NEW, prepare

ROOT = Path(__file__).resolve().parents[1]


def shapes(slide):
    return {s.name: s for s in slide.shapes}


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        prepare(self.path)
        template = os.environ.get('PJT05_TEST_TEMPLATE')
        template_option = ['--template', template] if template else ['--public-demo']
        self.run_cli('git', '--record', self.path / 'old-research.json', *template_option,
                     '--output', self.path / 'before')
        self.pptx = self.path / 'before/git.pptx'
        self.mapping = self.path / 'before/git-claim-map.json'
        self.evidence = self.path / 'new-evidence.json'
        self.plan = self.path / 'plan.json'
        self.output = self.path / 'after'

    def run_cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, '-m', 'pjt05', *map(str, args)],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def common(self):
        return ['--pptx', self.pptx, '--claim-map', self.mapping, '--new-evidence', self.evidence]

    def make_plan(self, ok=True):
        return self.run_cli('update-plan', *self.common(), '--output', self.plan, ok=ok)

    def do_apply(self, ok=True):
        return self.run_cli('update-apply', *self.common(), '--plan', self.plan,
                            '--claim-id', CID, '--output', self.output, ok=ok)

    def test_patch_only_selected_parts_and_preserve_lecturer_edits(self):
        p = Presentation(self.pptx)
        for idx in (4, 8):
            shape = p.slides[idx].shapes.add_textbox(Inches(1), Inches(2), Inches(3), Inches(.4))
            shape.text = f'講師追記 {idx}'
        # Another mapped claim is edited; never overwrite it or mislabel as checked.
        shapes(p.slides[5])['claim:git-04'].text_frame.paragraphs[0].runs[0].text = '講師が変更した別の主張'
        p.save(self.pptx)
        old_bytes = self.pptx.read_bytes()
        self.make_plan()
        self.assertEqual(old_bytes, self.pptx.read_bytes())
        self.assertFalse(self.output.exists())
        row = read_json(self.plan)['candidates'][0]
        self.assertEqual(row['state'], 'ready')
        self.assertEqual(row['fact_slot_change']['before_value'], 'git push')
        self.assertEqual(row['fact_slot_change']['after_value'], 'git init')
        self.do_apply()
        after = self.output / 'git-updated.pptx'
        self.assertEqual(old_bytes, self.pptx.read_bytes())
        a, b = Presentation(self.pptx), Presentation(after)
        self.assertEqual([s.slide_id for s in a.slides], [s.slide_id for s in b.slides])
        self.assertEqual(len(b.slides), 30)
        target_old, target_new = shapes(a.slides[4]), shapes(b.slides[4])
        self.assertEqual(target_old['claim:'+CID].text, OLD)
        self.assertEqual(target_new['claim:'+CID].text, NEW)
        self.assertIn('review:'+CID, target_old)
        self.assertNotIn('review:'+CID, target_new)
        self.assertNotEqual(target_old['source:'+CID].text, target_new['source:'+CID].text)
        self.assertEqual(target_new['source:'+CID].text_frame.paragraphs[0].runs[0].hyperlink.address,
                         row['after']['evidence']['url'])
        for name, shape in target_old.items():
            if name not in ('claim:'+CID, 'source:'+CID, 'review:'+CID):
                self.assertEqual(shape._element.xml, target_new[name]._element.xml, name)
            elif name != 'review:'+CID:
                # Geometry and font unaffected.
                other = target_new[name]
                self.assertEqual((shape.left, shape.top, shape.width, shape.height),
                                 (other.left, other.top, other.width, other.height))
                self.assertEqual(shape.text_frame.paragraphs[0].runs[0].font.size,
                                 other.text_frame.paragraphs[0].runs[0].font.size)
        with ZipFile(self.pptx) as old, ZipFile(after) as new:
            self.assertEqual(set(old.namelist()), set(new.namelist()))
            changed = {name for name in old.namelist() if old.read(name) != new.read(name)}
            self.assertEqual(changed, {'ppt/slides/slide5.xml', 'ppt/slides/_rels/slide5.xml.rels'})
        mapping = read_json(self.output / 'claim-map.json')
        self.assertIn('git-04', mapping['manual_conflicts'])
        prior = read_json(self.mapping)
        for cid, item in prior['claims'].items():
            if cid != CID:
                self.assertEqual(item, mapping['claims'][cid])
        item = mapping['claims'][CID]
        self.assertEqual(item['verdict']['status'], '支持される')
        for role, element in item['pptx']['elements'].items():
            self.assertEqual(element['text_sha256'], sha256(target_new[element['shape_name']].text.encode()).hexdigest())
        html = (self.output / 'review.html').read_text()
        self.assertIn(NEW, html)
        self.assertIn('講師編集後の本文・出典は未照合', html)
        self.assertIn(row['after']['evidence']['url'], html)
        self.assertIn('git-03', (self.output / 'diff.md').read_text())
        # Replay against updated map: no ready candidate, old plan rejected.
        self.pptx, self.mapping = after, self.output / 'claim-map.json'
        self.output = self.path / 'repeat'
        self.do_apply(ok=False)
        self.plan = self.path / 'repeat-plan.json'
        self.make_plan()
        self.assertEqual(read_json(self.plan)['candidates'][0]['state'], 'unchanged')
        self.do_apply(ok=False)
        self.assertFalse(self.output.exists())

    def test_target_manual_edit_after_preview(self):
        self.make_plan()
        p = Presentation(self.pptx)
        shapes(p.slides[4])['claim:'+CID].text_frame.paragraphs[0].runs[0].text = '講師の手修正'
        p.save(self.pptx)
        before = self.pptx.read_bytes()
        self.do_apply(ok=False)
        self.assertEqual(before, self.pptx.read_bytes())
        self.assertFalse(self.output.exists())
        self.plan = self.path / 'conflict-plan.json'
        self.make_plan()
        self.assertEqual(read_json(self.plan)['candidates'][0]['state'], 'conflict')

    def test_missing_target(self):
        p = Presentation(self.pptx)
        shape = shapes(p.slides[4])['source:'+CID]
        shape._element.getparent().remove(shape._element)
        p.save(self.pptx)
        self.make_plan()
        self.assertEqual(read_json(self.plan)['candidates'][0]['state'], 'conflict')
        self.do_apply(ok=False)
        self.assertFalse(self.output.exists())

    def test_insufficient_evidence_and_no_explicit_contradiction(self):
        original = read_json(self.evidence)
        for i, key in enumerate(('notes', 'contradicts')):
            bad = deepcopy(original)
            if key == 'contradicts':
                bad['claims'][CID].pop('fact_slot')
            else:
                bad['claims'][CID]['evidence'][key] = []
            write_json(self.evidence, bad)
            self.plan = self.path / f'insufficient{i}.json'
            self.make_plan()
            self.assertEqual(read_json(self.plan)['candidates'][0]['state'], 'review')
            self.do_apply(ok=False)
            self.assertFalse(self.output.exists())

    def test_wrong_deck_and_legacy_map(self):
        p = Presentation(self.pptx)
        p.core_properties.identifier = 'other-deck'
        p.save(self.pptx)
        self.assertIn('識別子', self.make_plan(ok=False).stderr)
        self.assertFalse(self.plan.exists())

    def test_plan_tamper_and_output_collision(self):
        self.make_plan()
        valid = read_json(self.plan)
        bad = deepcopy(valid)
        bad['candidates'][0]['after']['claim'] = '改変'
        write_json(self.plan, bad)
        self.do_apply(ok=False)
        self.assertFalse(self.output.exists())
        write_json(self.plan, valid)
        self.output.mkdir()
        self.do_apply(ok=False)
        self.assertEqual(list(self.output.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
