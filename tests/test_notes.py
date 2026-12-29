from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile
from io import BytesIO

from pptx import Presentation
from pjt05.core import read_json, write_json
from pjt05.notes import verify, body
from pjt05.update import open_deck, plan
from scripts.prepare_o1_demo import CID, OLD, NEW, prepare

ROOT=Path(__file__).resolve().parents[1]


class NotesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        template=os.getenv('PJT05_TEST_TEMPLATE')
        self.opt=['--template',template] if template else ['--public-demo']

    def cli(self,*args,code=0):
        r=subprocess.run([sys.executable,'-m','pjt05',*map(str,args)],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(r.returncode,code,r.stdout+r.stderr)
        return r

    def build(self,topic='git',notes=True,record=None,dest='deck',extra=()):
        output=self.path/dest
        self.cli(topic,'--record',record or ROOT/f'evidence/replay/{topic}-research.json',
                 *self.opt,'--output',output,*(['--speaker-notes'] if notes else []),*extra)
        return output/f'{topic}.pptx',read_json(output/f'{topic}-claim-map.json')

    def test_all_native_notes_both_topics_and_no_slide_regression(self):
        for t in ('git','agents'):
            p,m=self.build(t,extra=['--execution-examples'])
            baseline,b=self.build(t,False,dest='baseline',extra=['--execution-examples'])
            self.assertNotIn('speaker_notes',b)
            self.assertEqual(m['claims'],b['claims'])
            deck=Presentation(p)
            self.assertEqual(len(deck.slides),30)
            self.assertEqual(len(m['speaker_notes']['slides']),30)
            for n,slide in enumerate(deck.slides,1):
                row=m['speaker_notes']['slides'][str(n)]
                self.assertTrue(slide.has_notes_slide)
                f=body(slide)
                self.assertIn('話す要点',f.text)
                self.assertIn('出典',f.text)
                self.assertEqual([r.hyperlink.address for para in f.paragraphs for r in para.runs if r.hyperlink.address],
                                 [s['url'] for s in row['sources']])
                if row['claim_id']:
                    item=m['claims'][row['claim_id']]
                    self.assertEqual(row['mode'],'curated')
                    self.assertIn(item['verdict']['reason'],f.text)
                    if item['verdict']['status']!='支持される':
                        self.assertIn('元資料を確認するまでは事実として断定しない',f.text)
            self.assertEqual(verify(p,m)['counts'],{'matched':30,'conflict':0})
            with ZipFile(p) as a, ZipFile(baseline) as bzip:
                for n in range(1,31):
                    self.assertEqual(a.read(f'ppt/slides/slide{n}.xml'),bzip.read(f'ppt/slides/slide{n}.xml'))
                for name in bzip.namelist():
                    if name.startswith(('ppt/charts/','ppt/slideLayouts/','ppt/slideMasters/')):
                        self.assertEqual(a.read(name),bzip.read(name),name)
                    if name.startswith('ppt/embeddings/') and name.endswith('.xlsx'):
                        # XlsxWriter sets fresh document timestamps on each generation;
                        # compare every embedded workbook part except timestamp metadata.
                        with ZipFile(BytesIO(a.read(name))) as x, ZipFile(BytesIO(bzip.read(name))) as y:
                            self.assertEqual(set(x.namelist()),set(y.namelist()))
                            for entry in x.namelist():
                                if entry!='docProps/core.xml':
                                    self.assertEqual(x.read(entry),y.read(entry),entry)
            for suffix in ('sources','factcheck','research','visual-report'):
                self.assertEqual(read_json(p.parent/f'{t}-{suffix}.json'),read_json(baseline.parent/f'{t}-{suffix}.json'))

    def test_edit_save_reopen_and_recheck_without_writes(self):
        p,m=self.build()
        deck=Presentation(p)
        body(deck.slides[4]).paragraphs[1].runs[0].text='講師による追記'
        edited=self.path/'edited.pptx'
        deck.save(edited)
        self.assertIn('講師による追記',body(Presentation(edited).slides[4]).text)
        before=edited.read_bytes()
        out=self.path/'recheck'
        self.cli('verify-notes','--pptx',edited,'--claim-map',p.parent/'git-claim-map.json','--output',out,code=2)
        r=read_json(out/'notes-report.json')
        self.assertEqual(r['counts'],{'matched':29,'conflict':1})
        self.assertEqual(r['rows'][4]['state'],'conflict')
        self.assertEqual(before,edited.read_bytes())
        self.assertIn('競合 1',(out/'review.html').read_text())

    def test_hyperlink_edit_and_missing_notes_conflict(self):
        p,m=self.build()
        deck=Presentation(p)
        f=body(deck.slides[3]);r=next(r for para in f.paragraphs for r in para.runs if r.hyperlink.address)
        r.hyperlink.address='https://example.invalid/other'
        s=deck.slides[4]
        s.part.drop_rel(next(rel.rId for rel in s.part.rels.values() if rel.reltype.endswith('/notesSlide')))
        edited=self.path/'edited.pptx';deck.save(edited)
        self.assertEqual(verify(edited,m)['counts'],{'matched':28,'conflict':2})

    def test_wrong_deck_and_missing_manifest(self):
        p,m=self.build()
        other,_=self.build(dest='other')
        with self.assertRaises(ValueError): verify(other,m)
        m.pop('speaker_notes')
        with self.assertRaises(ValueError): verify(p,m)

    def test_o1_updates_only_target_note_and_protects_other_edits(self):
        prep=self.path/'input';prepare(prep)
        p,m=self.build(record=prep/'old-research.json')
        deck=Presentation(p)
        self.assertEqual(m['speaker_notes']['slides']['5']['mode'],'record-fallback')
        self.assertIn(OLD,body(deck.slides[4]).text)
        body(deck.slides[8]).paragraphs[1].runs[0].text='別ページの講師追記'
        deck.save(p)
        before=p.read_bytes()
        mapping=p.parent/'git-claim-map.json'
        common=['--pptx',p,'--claim-map',mapping,'--new-evidence',prep/'new-evidence.json']
        planpath=self.path/'plan.json'
        self.cli('update-plan',*common,'--output',planpath)
        self.assertEqual(read_json(planpath)['candidates'][0]['state'],'ready')
        out=self.path/'after'
        self.cli('update-apply',*common,'--plan',planpath,'--claim-id',CID,'--output',out)
        after=out/'git-updated.pptx'
        self.assertEqual(before,p.read_bytes())
        deck2=Presentation(after)
        self.assertNotIn(OLD,body(deck2.slides[4]).text)
        self.assertIn(NEW,body(deck2.slides[4]).text)
        self.assertIn('別ページの講師追記',body(deck2.slides[8]).text)
        self.assertEqual(verify(after,read_json(out/'claim-map.json'))['counts'],{'matched':29,'conflict':1})
        with ZipFile(p) as a, ZipFile(after) as b:
            self.assertEqual(set(a.namelist()),set(b.namelist()))
            diff={n for n in a.namelist() if a.read(n)!=b.read(n)}
            self.assertEqual(diff,{'ppt/slides/slide5.xml','ppt/slides/_rels/slide5.xml.rels',
                                   'ppt/notesSlides/notesSlide5.xml','ppt/notesSlides/_rels/notesSlide5.xml.rels'})

    def test_o1_rejects_target_note_edit_and_preserves_input(self):
        prep=self.path/'input';prepare(prep)
        p,m=self.build(record=prep/'old-research.json')
        common=['--pptx',p,'--claim-map',p.parent/'git-claim-map.json','--new-evidence',prep/'new-evidence.json']
        planned=self.path/'plan.json'
        self.cli('update-plan',*common,'--output',planned)
        deck=Presentation(p);body(deck.slides[4]).paragraphs[1].runs[0].text='講師編集';deck.save(p)
        before=p.read_bytes()
        self.cli('update-apply',*common,'--plan',planned,'--claim-id',CID,'--output',self.path/'after',code=1)
        self.assertEqual(before,p.read_bytes())
        self.assertFalse((self.path/'after').exists())
        self.assertEqual(plan(open_deck(p,m),m,read_json(prep/'new-evidence.json'))['candidates'][0]['state'],'conflict')


if __name__=='__main__':
    unittest.main()
