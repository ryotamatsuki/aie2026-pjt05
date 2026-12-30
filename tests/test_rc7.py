import tempfile,unittest,os
from pathlib import Path
from pptx import Presentation
from pjt05 import core,modules,coverage
from evaluation.rc6_followup.browser import generate,revise

class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        record=core.read_json(Path('evidence/replay/agents-research.json'))
        for tag in ['before','after']:
            p,m=generate(revise(record,'old' if tag=='before' else 'new'),cls.root/tag,os.getenv('PJT05_TEST_TEMPLATE'))
            setattr(cls,tag,(p,m,core.read_json(m)))
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def edit(self,mode,n=12):
        p,mp,m=self.before;c,cp,cm=self.after
        d=Presentation(p);s=d.slides[n-1];t='Dreamingは全ビルドで利用可能'
        if mode=='note':s.notes_slide.notes_text_frame.add_paragraph().text=t
        elif mode=='shape':s.shapes.add_shape(1,0,0,50000,50000)
        else:s.shapes.add_textbox(0,0,50000,50000).text=t
        path=self.root/(mode+str(n)+'.pptx');d.save(path)
        rows=modules.plan(path,m,c,cm)
        if n==12:
            self.assertEqual(rows[0]['state'],'review')
            with self.assertRaises(ValueError):
                modules.apply(path,mp,c,cp,dict(modules.binding(path,mp,c,cp,rows),selected=['agents-10']),self.root/'bad.pptx')
            self.assertFalse((self.root/'bad.pptx').exists())
        else:
            self.assertEqual(rows[0]['state'],'candidate')
            target=self.root/'ok.pptx'
            modules.apply(path,mp,c,cp,dict(modules.binding(path,mp,c,cp,rows),selected=['agents-10']),target)
            self.assertIn(t,[x.text for x in Presentation(target).slides[n-1].shapes if x.has_text_frame])
        if mode!='shape':
            rows=coverage.prioritize(coverage.inventory(path,m),m)['items']
            self.assertEqual([x['priority'] for x in rows if x['text']==t],['other_required'])
    def test_extra_text(self): self.edit('text')
    def test_extra_shape(self): self.edit('shape')
    def test_extra_note(self): self.edit('note')
    def test_unrelated(self): self.edit('text',11)

class Integrity(unittest.TestCase):
    def test_bad_input(self):
        from evaluation.rc7.replay import validate
        with self.assertRaisesRegex(ValueError,'ハッシュ'):
            validate({'record':Path(__file__)},{'record':'0'*64})

    def test_replay_rejects_internal_output_before_writes(self):
        from evaluation.rc7 import replay
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "repo"
            root.mkdir()
            link = root.parent / "alias"
            link.symlink_to(root, target_is_directory=True)
            with patch.object(replay.compare, "ROOT", root):
                for dest in (root / "replay", link / "replay", root):
                    argv = ["replay", "--out", str(dest), "--bundle", tmp,
                            "--template", tmp, "--git-original", tmp, "--agents-original", tmp]
                    with self.subTest(dest=dest), patch("sys.argv", argv), patch.object(replay, "validate") as validate:
                        with self.assertRaisesRegex(ValueError, "リポジトリ外"):
                            replay.main()
                        validate.assert_not_called()
                        self.assertEqual(list(root.iterdir()), [])
