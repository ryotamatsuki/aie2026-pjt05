import unittest
from pathlib import Path
from evaluation.rc3_current import match,validate,evaluate,BASE,S,R,U
from evaluation.rc3_selective_education import selective
from pjt05 import core
class CurrentTests(unittest.TestCase):
    def test_exact_matching_and_evidence_validation(self):
        r=core.read_json(BASE/'sources.json')['switch']
        self.assertTrue(match('https://git-scm.com/docs/git-switch/',r))
        self.assertTrue(match('https://git-scm.com/docs/git-switch/2.23.0.html',r))
        self.assertFalse(match('https://git-scm.com/docs/git-switch/2.23.0/evil',r))
        self.assertFalse(match('https://git-scm.com/docs/git-switch-evil',r))
        self.assertFalse(match('https://git-scm.com/docs/git-switch?x=1',r))
        self.assertFalse(validate({'notes':[{'id':'a:1'}]},{'status':S,'ids':['invented'],'reason':'x'})['valid'])
    def test_disagreement_and_missing_source_hold(self):
        x={'id':'a','claim':'x','sources':['z']}
        a={'a':{'status':S,'valid':True,'ids':['z:1']}}
        b={'a':{'status':R,'valid':True,'ids':['z:1']}}
        self.assertEqual(evaluate([x],{'z':{'notes':['x']}},a,b)[0]['agreement'],U)
        self.assertFalse(evaluate([x],{},a,a)[0]['adjudicated'])
    def test_selective_preserves_facts(self):
        for t in ('git','agents'):
            r=selective(t);a,b=core.draft_from_record(r);c,d=core.draft_from_record(core.read_json(Path(f'evidence/replay/{t}-research.json')))
            self.assertEqual(b,d)
            self.assertEqual([x['claim'] for x in a],[x['claim'] for x in c])
            self.assertEqual(sum('learning_cue' in x for x in a),10)
            self.assertFalse(any('learning_answer' in x for x in a))

    def test_actual_scope_gate_preserves_broad_claim_holds(self):
        from evaluation.rc3_current_review import adjudicate
        from copy import deepcopy
        d=Path('evidence/rc3/current')
        acq=core.read_json(d/'retry-acquisition.json');result=core.read_json(d/'retry-result.json')
        r=adjudicate(acq,result);self.assertEqual(r['supported_candidates'],5)
        self.assertEqual({x['id'] for x in r['rows'] if x['model_agreement']==S and x['candidate_status']==U},{'agents-05','agents-24'})
        bad=deepcopy(acq);bad['sources']['switch']['retrieved_text_sha256']='0'*64
        self.assertEqual(next(x for x in adjudicate(bad,result)['rows'] if x['id']=='git-12')['candidate_status'],U)

    def test_version_preflight_fail_closed(self):
        from pjt05.versioned import stable_tag
        from evaluation.rc3_current import acquire
        from datetime import date
        self.assertEqual(stable_tag([{'name':'v1.0.0-alpha.7'},{'name':'v0.30.0'},{'name':'v0.9.0'}]),'v0.30.0')
        class NewRelease:
            def observed_stable(self,repo):return 'v99.0.0'
        rules={'switch':core.read_json(BASE/'sources.json')['switch']}
        ev,audit=acquire(rules,date(2026,12,30),{},NewRelease())
        self.assertFalse(ev);self.assertEqual(audit['switch']['state'],'version-review-required')
