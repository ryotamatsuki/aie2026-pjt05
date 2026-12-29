import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from pjt05 import core
class WorkflowTests(unittest.TestCase):
    def test_draft_and_saved_update_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);out=base/'create'
            opt=['--template',os.environ['PJT05_TEST_TEMPLATE']] if os.getenv('PJT05_TEST_TEMPLATE') else ['--public-demo']
            result=subprocess.run([sys.executable,'-m','pjt05','workflow','git',*opt,'--output',str(out)],capture_output=True)
            self.assertIn(result.returncode,(0,2))
            r=core.read_json(out/'workflow.json')
            self.assertFalse(r['distribution_ready']);self.assertTrue(r['originals_unchanged'])
            self.assertTrue((out/'draft/git-review.html').exists())
            e=base/'evidence.json'
            core.write_json(e,{'schema_version':1,'topic':'git','research_mode':'live','claims':{}})
            preview=base/'preview'
            subprocess.run([sys.executable,'-m','pjt05','workflow','git','--pptx',str(out/'draft/git.pptx'),'--claim-map',str(out/'draft/git-claim-map.json'),'--evidence',str(e),'--output',str(preview)],check=True,capture_output=True)
            r=core.read_json(preview/'workflow.json')
            self.assertEqual(r['candidates'],[]);self.assertTrue(r['originals_unchanged'])
            self.assertFalse(r['auto_apply']);self.assertFalse(list(preview.glob('*.pptx')))
