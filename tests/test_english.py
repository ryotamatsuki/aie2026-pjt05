import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from pptx import Presentation

from pjt05.core import read_json
from pjt05.english import baseline, build, verify, translate, validated, CATALOG

ROOT=Path(__file__).resolve().parents[1]


class EnglishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        template=os.getenv('PJT05_TEST_TEMPLATE')
        opt=['--template',template] if template else ['--public-demo']
        cls.paths={}
        for t in ('git','agents'):
            d=cls.root/t
            subprocess.run([sys.executable,'-m','pjt05',t,'--record',str(ROOT/f'evidence/replay/{t}-research.json'),
                            *opt,'--speaker-notes','--execution-examples','--output',str(d)],check=True,capture_output=True)
            j=d/f'{t}.pptx';m=d/f'{t}-claim-map.json';out=cls.root/f'{t}-en'
            e=build(j,m,out)
            cls.paths[t]=(j,m,e,out/'english-map.json')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_both_topics(self):
        for t,paths in self.paths.items():
            with self.subTest(t=t):
                r=verify(*paths)
                self.assertTrue(r['passed'],r)
                self.assertEqual((r['slides'],r['claims'],r['visuals'],r['notes']),(30,27,4,30))
                self.assertEqual(r['examples'],8 if t=='git' else 2)
                self.assertEqual(r['unverified_claims'],10 if t=='git' else 6)
                self.assertEqual(len(read_json(paths[3])['rows']),30)

    def test_unsupported_or_wrong_input_is_refused(self):
        j,m,_,_=self.paths['git']
        with self.assertRaises(ValueError): validated(j,self.paths['agents'][1])
        deck=Presentation(j)
        next(s for s in deck.slides[4].shapes if s.name.startswith('execution-expected:')).text='Changed expected output'
        path=self.root/'modified-ja.pptx';deck.save(path)
        with self.assertRaises(ValueError): validated(path,m)
        with self.assertRaises(ValueError): translate('未知の文章',read_json(CATALOG))

    def test_changed_english_fails_verify(self):
        j,m,e,em=self.paths['agents']
        deck=Presentation(e)
        next(s for s in deck.slides[15].shapes if s.has_chart).chart._element.xpath('.//c:numCache/c:pt/c:v')[0].text='999'
        path=self.root/'modified-en.pptx';deck.save(path)
        r=verify(j,m,path,em)
        self.assertFalse(r['passed'])
        self.assertFalse(r['checks']['numeric_chart_values'])


if __name__=='__main__':
    unittest.main()
