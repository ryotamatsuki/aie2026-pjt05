"""O-2 acceptance checks on the actual serialized OOXML, no external API."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import os
import subprocess
import sys
import unittest
from xml.etree import ElementTree as ET

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Inches

from pjt05.core import read_json, draft_from_record
from pjt05.update import plan
from pjt05.visuals import load_visuals, select_visuals, validate_spec

ROOT = Path(__file__).resolve().parents[1]
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def xlsx_cells(blob):
    with ZipFile(BytesIO(blob)) as z:
        sheet = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
        shared = ET.fromstring(z.read('xl/sharedStrings.xml'))
        strings = [''.join(t.text or '' for t in s.findall('.//m:t', NS)) for s in shared]
        result = {}
        for cell in sheet.findall('.//m:c', NS):
            v = cell.find('m:v', NS)
            if v is not None:
                result[cell.attrib['r']] = strings[int(v.text)] if cell.get('t') == 's' else float(v.text)
        return result


class VisualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.path = Path(cls.temp.name)
        template = os.environ.get('PJT05_TEST_TEMPLATE')
        cls.options = ['--template', template] if template else ['--public-demo']
        for t in ('git', 'agents'):
            for opts, directory in (([], 'visual'), (['--no-visuals'], 'baseline')):
                subprocess.run([sys.executable, '-m', 'pjt05', t, '--record',
                                str(ROOT / f'evidence/replay/{t}-research.json'),
                                *cls.options, *opts, '--output', str(cls.path / directory)],
                               cwd=ROOT, check=True, capture_output=True)

    def decks(self, topic):
        d = self.path / 'visual'
        return Presentation(d / f'{topic}.pptx'), read_json(d / f'{topic}-claim-map.json')

    def test_native_objects_and_workbook_agree_with_config(self):
        for topic in ('git', 'agents'):
            deck, mapping = self.decks(topic)
            report = read_json(self.path / 'visual' / f'{topic}-visual-report.json')
            specs = load_visuals(ROOT / 'topics/visuals.json', topic)
            self.assertEqual(set(report['visuals']), set(specs))
            self.assertEqual(len(deck.slides), 30)
            self.assertEqual(len(mapping['claims']), 27)
            for cid, spec in specs.items():
                item = mapping['claims'][cid]
                meta = item['pptx']['visual']
                self.assertEqual(meta['spec'], spec)
                self.assertEqual(meta, report['visuals'][cid])
                self.assertEqual(meta['source_id'], item['evidence']['source_id'])
                slide = deck.slides[item['pptx']['slide_number']-1]
                objects = {s.name: s for s in slide.shapes}
                for ref in meta['objects']:
                    shape = objects[ref['shape_name']]
                    self.assertEqual(shape.shape_id, ref['shape_id'])
                    self.assertNotEqual(shape.shape_type, MSO_SHAPE_TYPE.PICTURE)
                    self.assertGreaterEqual(shape.left, Inches(.73))
                    self.assertLessEqual(shape.left + shape.width, Inches(8.30))
                    self.assertGreaterEqual(shape.top, Inches(2.54))
                    self.assertLessEqual(shape.top + shape.height, Inches(5.76))
                prefix = f'visual:{cid}:'
                if spec['kind']=='diagram':
                    for i, node in enumerate(spec['nodes'], 1):
                        self.assertEqual(objects[prefix+f'node-{i}'].text, node)
                    for i in range(1, len(spec['nodes'])):
                        conn = objects[prefix+f'connector-{i}']
                        self.assertEqual(conn.shape_type, MSO_SHAPE_TYPE.LINE)
                        self.assertIn('stCxn', conn._element.xml)
                        self.assertIn('endCxn', conn._element.xml)
                    if 'return_label' in spec:
                        self.assertEqual(objects[prefix+'return'].text, spec['return_label'])
                elif spec['kind']=='table':
                    table = objects[prefix+'table'].table
                    self.assertEqual([[table.cell(i,j).text for j in range(len(table.columns))]
                                      for i in range(len(table.rows))], [spec['headers']]+spec['rows'])
                else:
                    chart = objects[prefix+'chart'].chart
                    self.assertEqual([c.label for c in chart.plots[0].categories], spec['categories'])
                    self.assertEqual(chart.value_axis.minimum_scale, 0)
                    self.assertEqual([s.name for s in chart.series], [s['name'] for s in spec['series']])
                    self.assertEqual([list(s.values) for s in chart.series], [s['values'] for s in spec['series']])
                    workbook = xlsx_cells(chart.part.chart_workbook.xlsx_part.blob)
                    for row, cat in enumerate(spec['categories'], 2):
                        self.assertEqual(workbook[f'A{row}'], cat)
                        for col, series in enumerate(spec['series'], 1):
                            self.assertEqual(workbook[f'{chr(65+col)}{row}'], series['values'][row-2])
                            self.assertEqual(workbook[f'{chr(65+col)}1'], series['name'])
                    self.assertIn(item['evidence']['url'], workbook[f'A{len(spec["categories"])+3}'])
                    self.assertIn('実測値ではない', objects[prefix+'caption'].text)

    def test_edit_native_objects_save_and_reopen_both_topics(self):
        for topic in ('git', 'agents'):
            deck, mapping = self.decks(topic)
            changes = []
            for cid, item in mapping['claims'].items():
                meta = item['pptx'].get('visual')
                if not meta: continue
                slide = deck.slides[item['pptx']['slide_number']-1]
                objects = {s.name:s for s in slide.shapes}
                prefix = f'visual:{cid}:'
                if meta['kind']=='diagram':
                    shape = objects[prefix+'node-1']
                    shape.text = '講師編集'
                    changes.append((item['pptx']['slide_number'], shape.name, 'diagram', '講師編集'))
                elif meta['kind']=='table':
                    shape = objects[prefix+'table']
                    shape.table.cell(1,0).text = '講師編集'
                    changes.append((item['pptx']['slide_number'], shape.name, 'table', '講師編集'))
                else:
                    shape = objects[prefix+'chart']
                    spec = meta['spec']
                    data = CategoryChartData()
                    data.categories = spec['categories']
                    values = deepcopy(spec['series'])
                    values[0]['values'][0] = 1 if values[0]['values'][0] != 1 else 2
                    for serie in values:
                        data.add_series(serie['name'], serie['values'])
                    shape.chart.replace_data(data)
                    changes.append((item['pptx']['slide_number'], shape.name, 'chart', values[0]['values'][0]))
            out = self.path / f'{topic}-edited.pptx'
            deck.save(out)
            reopened = Presentation(out)
            for number, name, kind, value in changes:
                shape = next(s for s in reopened.slides[number-1].shapes if s.name==name)
                actual = shape.text if kind=='diagram' else shape.table.cell(1,0).text if kind=='table' else shape.chart.series[0].values[0]
                self.assertEqual(actual, value)
                if kind == 'chart':
                    cells = xlsx_cells(shape.chart.part.chart_workbook.xlsx_part.blob)
                    self.assertEqual(cells['B2'], value)

    def test_regression_without_visuals_and_unmodified_claims(self):
        for topic in ('git','agents'):
            on, mapping = self.decks(topic)
            off = Presentation(self.path / 'baseline' / f'{topic}.pptx')
            for kind in ('factcheck','sources','research'):
                a = read_json(self.path / 'visual' / f'{topic}-{kind}.json')
                b = read_json(self.path / 'baseline' / f'{topic}-{kind}.json')
                self.assertEqual(a,b)
            previous = read_json(self.path / 'baseline' / f'{topic}-claim-map.json')
            for cid,item in mapping['claims'].items():
                b = previous['claims'][cid]
                for k in ('claim','evidence','verdict','slide_title'):
                    self.assertEqual(item[k], b[k])
                n = item['pptx']['slide_number']-1
                self.assertEqual(on.slides[n].slide_id, off.slides[n].slide_id)
                if 'visual' not in item['pptx']:
                    self.assertEqual([s._element.xml for s in on.slides[n].shapes],
                                     [s._element.xml for s in off.slides[n].shapes])
                else:
                    # Keep both original exercise and check text even when reflowed.
                    old = {s.text for s in off.slides[n].shapes if s.has_text_frame}
                    new = {s.text for s in on.slides[n].shapes if s.has_text_frame}
                    self.assertTrue(old <= new)
            self.assertTrue(all('visual' not in c['pptx'] for c in previous['claims'].values()))
            self.assertEqual((self.path / 'visual' / f'{topic}-review.html').read_text().count('<article id="slide-'),30)

    def test_unsafe_or_invalid_visual_is_not_generated(self):
        record = read_json(ROOT / 'evidence/replay/git-research.json')
        cards, checks = draft_from_record(record)
        specs = load_visuals(ROOT / 'topics/visuals.json','git')
        target = next(i for i,c in enumerate(cards) if c['id']=='git-04')
        checks[target]['status'] = '確認できない'
        active, decisions = select_visuals(record,cards,checks,specs)
        self.assertNotIn('git-04',active)
        self.assertEqual(next(d for d in decisions if d['claim_id']=='git-04')['state'],'skipped')
        bad = deepcopy(specs['git-07'])
        bad['series'][0]['values'] = [1, 200]
        with self.assertRaises(ValueError):
            validate_spec('git-07', bad)

    def test_o1_does_not_make_visual_stale(self):
        deck, mapping = self.decks('git')
        cid = 'git-04'
        old = mapping['claims'][cid]
        new = '検証用の変更案。'
        evidence = deepcopy(old['evidence'])
        evidence['notes'] = [new]
        evidence['contradicts'] = [old['claim']]
        update = {'schema_version':1,'topic':'git','claims':{cid:{'claim':new,'evidence':evidence}}}
        row = plan(deck,mapping,update)['candidates'][0]
        self.assertEqual(row['state'],'review')
        self.assertIn('図表',row['reason'])


if __name__ == '__main__':
    unittest.main()
