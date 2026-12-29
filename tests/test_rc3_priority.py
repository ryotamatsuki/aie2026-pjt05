import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from pptx import Presentation
from pjt05.coverage import inventory,prioritize
from pjt05 import core

ROOT=Path(__file__).resolve().parents[1]
class PriorityTests(unittest.TestCase):
    def test_copy_and_execution_safety(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);opt=['--template',os.environ['PJT05_TEST_TEMPLATE']] if os.getenv('PJT05_TEST_TEMPLATE') else ['--public-demo']
            subprocess.run([sys.executable,'-m','pjt05','git',*opt,'--speaker-notes','--verify-execution','--record','evidence/replay/git-research.json','--output',t],cwd=ROOT,check=True,capture_output=True)
            p=d/'git.pptx';m=core.read_json(d/'git-claim-map.json');r=core.read_json(d/'git-execution-report.json')
            a=prioritize(inventory(p,m),m,r)
            self.assertEqual(a['priority_counts']['body_required'],9)
            self.assertTrue(a['rc3_copy_links'])
            self.assertFalse(a['distribution_ready'])
            if r['counts']['passed']:
                self.assertTrue(any(x['role']=='execution' and x['priority']=='recommended' for x in a['items']))
            stale=dict(r,pptx_sha256='invalid')
            b=prioritize(inventory(p,m),m,stale)
            self.assertTrue(all(x['priority']=='other_required' for x in b['items'] if x['role']=='execution'))
            deck=Presentation(p);s=deck.slides[4]
            note=next(q for q in s.notes_slide.notes_text_frame.paragraphs if q.text.startswith('主張ID'))
            note.text='主張ID git-03 ／ 判定：必ず2027年1月1日に完了する'
            ex=next(q for q in s.notes_slide.notes_text_frame.paragraphs if q.text.startswith('発問：'))
            ex.text='発問：git status --bad は必ず成功する'
            p2=d/'modified.pptx';deck.save(p2)
            bad=prioritize(inventory(p2,m),m,r)
            for value in (note.text,ex.text):
                x=next(x for x in bad['items'] if x['text']==value)
                self.assertEqual(x['priority'],'other_required')
                self.assertIsNone(x['rc3_duplicate'])
            self.assertTrue(all(x['priority']=='other_required' for x in bad['items'] if x['role']=='execution'))
            self.assertEqual(a['counts'],inventory(p,m)['counts'])
            self.assertEqual(len(a['items']),sum(len(g['element_ids']) for g in a['groups']))
