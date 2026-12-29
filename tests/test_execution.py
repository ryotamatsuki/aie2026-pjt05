"""O-3 acceptance: real sandbox, expected state, tamper refusal, and regressions."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import os
import subprocess
import sys
import unittest

from pptx import Presentation
from pjt05.core import read_json, draft_from_record
from pjt05.execution import catalog, select_examples, verify, run_approved, _isolated_run
from pjt05.update import plan

ROOT=Path(__file__).resolve().parents[1]


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.path=Path(cls.temp.name)
        template=os.environ.get('PJT05_TEST_TEMPLATE')
        options=['--template',template] if template else ['--public-demo']
        for topic in ('git','agents'):
            for extra,folder in [([], 'baseline'),(['--execution-examples'],'examples')]:
                subprocess.run([sys.executable,'-m','pjt05',topic,'--record',
                    str(ROOT/f'evidence/replay/{topic}-research.json'),*options,*extra,
                    '--output',str(cls.path/folder)],cwd=ROOT,check=True,capture_output=True)
        probe=run_approved('git-05',catalog()['git-05'])
        cls.sandbox=probe['state']!='unavailable'
        if cls.sandbox:
            assert probe['state']=='passed',probe

    def paths(self,topic):
        return (self.path/'examples'/f'{topic}.pptx',self.path/'examples'/f'{topic}-claim-map.json')

    def test_actual_commands_in_both_decks(self):
        if not self.sandbox:
            self.skipTest('Linux namespace sandbox unavailable; never run on host')
        for topic,count in [('git',8),('agents',2)]:
            p,m=self.paths(topic)
            original=sha256(p.read_bytes()).hexdigest()
            result=verify(p,read_json(m))
            self.assertEqual(result['counts']['passed'],count)
            self.assertEqual(result['counts']['not_applicable'],27-count)
            self.assertEqual(sum(result['counts'].values()),27)
            self.assertEqual(result['counts']['failed']+result['counts']['blocked']+result['counts']['unavailable'],0)
            for r in result['rows']:
                if r['state']=='passed':
                    self.assertTrue(all(r['isolation'].values()))
                    self.assertTrue(all(c['passed'] for c in r['checks']))
                    self.assertTrue(all(s['exit_code']==0 for s in r['steps']))
            self.assertEqual(sha256(p.read_bytes()).hexdigest(),original)

    def test_successful_exit_is_not_enough_and_invalid_command(self):
        if not self.sandbox: self.skipTest('Linux namespace sandbox unavailable')
        spec=deepcopy(catalog()['git-11'])
        # Trusted negative control: safe commands, never supplied by a deck or outside input.
        spec['code']='git switch main'
        self.assertEqual(run_approved('git-11',spec)['state'],'blocked')
        r=_isolated_run('git-11',spec)
        self.assertEqual(r['state'],'failed')
        self.assertEqual(r['steps'][0]['exit_code'],0)
        self.assertFalse(r['checks'][0]['passed'])
        spec['code']='git switch --not-a-real-option'
        r=_isolated_run('git-11',spec)
        self.assertEqual(r['state'],'failed')
        self.assertNotEqual(r['steps'][0]['exit_code'],0)

    def test_tampered_text_and_forged_hash_never_execute(self):
        p,m=self.paths('git')
        mapping=read_json(m)
        item=mapping['claims']['git-11']
        deck=Presentation(p)
        slide=deck.slides[item['pptx']['slide_number']-1]
        code=next(s for s in slide.shapes if s.name=='execution:git-11')
        code.text='git switch main'
        changed=self.path/'tampered.pptx'
        deck.save(changed)
        item['pptx']['execution']['code']=code.text
        item['pptx']['execution']['text_sha256']=sha256(code.text.encode()).hexdigest()
        called=[]
        def runner(cid,spec):
            called.append(cid)
            return {'state':'passed'}
        result=verify(changed,mapping,runner)
        self.assertNotIn('git-11',called)
        self.assertEqual(next(r for r in result['rows'] if r['claim_id']=='git-11')['state'],'blocked')

    def test_expectation_manual_edit_and_wrong_deck(self):
        p,m=self.paths('git')
        mapping=read_json(m)
        deck=Presentation(p)
        slide=deck.slides[12]
        next(s for s in slide.shapes if s.name=='execution-expected:git-11').text='期待する結果：main'
        changed=self.path/'expected-edit.pptx';deck.save(changed)
        r=verify(changed,mapping,lambda cid,spec: {'state':'passed'})
        self.assertEqual(r['counts']['blocked'],1)
        with self.assertRaises(ValueError):
            verify(self.paths('agents')[0],mapping)

    def test_no_examples_by_default_and_no_regression(self):
        for t,count in [('git',8),('agents',2)]:
            p,m=self.paths(t)
            before=self.path/'baseline'/f'{t}.pptx'
            baseline=read_json(self.path/'baseline'/f'{t}-claim-map.json')
            after=read_json(m)
            actual=[]
            for cid,c in after['claims'].items():
                old=baseline['claims'][cid]
                self.assertEqual({k:v for k,v in c.items() if k!='pptx'},{k:v for k,v in old.items() if k!='pptx'})
                self.assertEqual(c['pptx'].get('visual'),old['pptx'].get('visual'))
                if 'execution' in c['pptx']:
                    actual.append(c['pptx']['slide_number'])
            self.assertEqual(len(actual),count)
            with ZipFile(before) as a, ZipFile(p) as b:
                self.assertEqual([i for i in range(1,31) if a.read(f'ppt/slides/slide{i}.xml')!=b.read(f'ppt/slides/slide{i}.xml')],actual)
            self.assertEqual(verify(before,baseline,lambda *a: self.fail('must not execute'))['counts']['not_requested'],count)

    def test_changed_claim_not_eligible_and_o1_gate(self):
        record=read_json(ROOT/'evidence/replay/git-research.json')
        cards,checks=draft_from_record(record)
        card=next(c for c in cards if c['id']=='git-11')
        card['claim']='verification example'
        self.assertNotIn('git-11',select_examples(record,cards,checks))
        p,m=self.paths('git');mapping=read_json(m);cid='git-11'
        old=mapping['claims'][cid]
        evidence=deepcopy(old['evidence']);new='検証用の変更案。'
        evidence['notes']=[new];evidence['contradicts']=[old['claim']]
        update={'schema_version':1,'topic':'git','claims':{cid:{'claim':new,'evidence':evidence}}}
        row=plan(Presentation(p),mapping,update)['candidates'][0]
        self.assertEqual(row['state'],'review');self.assertIn('O-3',row['reason'])

    def test_unavailable_never_marked_passed(self):
        p,m=self.paths('git')
        r=verify(p,read_json(m),lambda *a: {'state':'unavailable','reason':'test'})
        self.assertEqual(r['counts']['passed'],0)
        self.assertEqual(r['counts']['unavailable'],8)


if __name__=='__main__': unittest.main()
