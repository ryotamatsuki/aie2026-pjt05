import collections
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser

from pptx import Presentation
from pjt05 import core
from pjt05.coverage import inventory, prioritize, publish
from pjt05.review import write_review
from evaluation.hybrid_run import replay_sensitivity, sensitivity, normalize_url

ROOT=Path(__file__).resolve().parents[1]

class Links(HTMLParser):
    def __init__(self):
        super().__init__();self.ids=[];self.refs=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if 'id' in d:self.ids.append(d['id'])
        if d.get('href','').startswith('#'):self.refs.append(d['href'][1:])

class RC2Tests(unittest.TestCase):
    def test_sensitivity_frozen_and_no_overlap(self):
        r=replay_sensitivity()
        self.assertEqual(r['excluded_groups'],['h11','h12'])
        self.assertEqual(len(r['excluded_ids']),12)
        for k,a,b in [('single',117,105),('grounded',110,98),('hybrid',112,100)]:
            self.assertEqual((r['full'][k]['correct'],r['full'][k]['n']),(a,120))
            self.assertEqual((r['excluded'][k]['correct'],r['excluded'][k]['n']),(b,108))
        s=core.STATUSES[0]
        rows=[dict(id='x-1',gold=s,single=s,grounded=s,hybrid=s)]
        a=sensitivity(rows,{'x-1':'https://example.org/v1#s'},['https://example.org/v2'])
        self.assertEqual(a['excluded_ids'],[]);self.assertEqual(a['full'],a['excluded'])
        self.assertEqual(normalize_url('HTTPS://EXAMPLE.org/v1?q=2#s'),'https://example.org/v1?q=2')
        self.assertNotEqual(normalize_url('https://example.org/v1?q=2'),normalize_url('https://example.org/v1?q=1'))

    def test_replay_and_mutations_and_links(self):
        opt=['--template',os.environ['PJT05_TEST_TEMPLATE']] if os.getenv('PJT05_TEST_TEMPLATE') else ['--public-demo']
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            for topic,unknown in [('git',9),('agents',6)]:
                subprocess.run([sys.executable,'-m','pjt05',topic,*opt,'--speaker-notes','--verify-execution',
                    '--record',str(ROOT/f'evidence/replay/{topic}-research.json'),'--output',td],check=True,cwd=ROOT)
                path=out/f'{topic}.pptx';m=core.read_json(out/f'{topic}-claim-map.json')
                a=core.read_json(out/f'{topic}-coverage.json')
                self.assertEqual(a['priority_counts']['body_required'],unknown)
                self.assertFalse(a['distribution_ready'])
                self.assertEqual(len(m['claims']),27)
                self.assertEqual(len(a['items']),sum(a['counts'].values()))
                ids=[v for g in a['groups'] for v in g['element_ids']]
                self.assertEqual(collections.Counter(ids),collections.Counter(x['id'] for x in a['items']))
                if opt==['--public-demo']:
                    self.assertEqual(a['counts'],dict(zip(('支持される','確認できない','非事実'),(18,525,112) if topic=='git' else (21,485,112))))
                parser=Links();parser.feed((out/f'{topic}-review.html').read_text())
                self.assertFalse(set(parser.refs)-set(parser.ids))
                self.assertEqual(len(parser.ids),len(set(parser.ids)))
            path=out/'git.pptx';m=core.read_json(out/'git-claim-map.json')
            deck=Presentation(path)
            slide=deck.slides[6]
            next(s for s in slide.shapes if s.has_text_frame and '編集直後' in s.text).text='git status --incorrect'
            slide.notes_slide.notes_text_frame.add_paragraph().text='2027年1月1日に必ず実行'
            slide.notes_slide.notes_text_frame.add_paragraph().text='条件が異なる場合は実行しない'
            next(s.table for s in deck.slides[1].shapes if s.has_table).cell(0,0).text='9999'
            chart=next(s.chart for sl in deck.slides for s in sl.shapes if s.has_chart)
            chart._chartSpace.xpath('.//c:v')[0].text='123456'
            m['manual_conflicts']={'git-01':'講師が変更'}
            deck.save(path)
            executions={'rows':[dict(claim_id='git-05',slide_number=7,state='failed',reason='fixture mismatch'),
                                dict(claim_id='git-07',slide_number=9,state='unavailable',reason='no sandbox')]}
            data=prioritize(inventory(path,m),m,executions)
            for x in ['git status --incorrect','2027年1月1日に必ず実行','条件が異なる場合は実行しない','9999','123456']:
                self.assertTrue(any(r['text']==x and r['priority']=='other_required' for r in data['items']),x)
            self.assertTrue(any(r['related_claim']=='git-01' and r['priority']=='body_required' for r in data['items']))
            self.assertEqual({r['state'] for r in data['events']},{'failed','unavailable'})
            self.assertFalse(data['distribution_ready'])
            html=out/'mutation.html';write_review(html,m['title'],m,coverage=True);publish(path,m,html,execution_report=executions)
            parser=Links();parser.feed(html.read_text());self.assertFalse(set(parser.refs)-set(parser.ids))
            self.assertIn('隔離環境なし（未実行）',html.read_text())
