import unittest
from copy import deepcopy
from pathlib import Path
from datetime import date
from pjt05 import core
from pjt05.maintenance import select_route,decide
from pjt05.semantic import S,R,U
from evaluation.rc4_demo import inputs
from evaluation.rc4_policy import run
ROOT=Path(__file__).resolve().parents[1]
class RC4Tests(unittest.TestCase):
    def test_routes_do_not_reclassify(self):
        self.assertEqual(select_route(S),'standard')
        self.assertEqual(select_route(U),'additional-research')
        self.assertEqual(select_route(R),'independent-review')
        self.assertEqual(select_route(S,critical=True),'independent-review')
        self.assertEqual(select_route(S,fresh=False),'version-review')
        self.assertEqual(select_route(S,sufficient=False),'additional-research')
    def test_frozen_standard_no_regression(self):
        stats=run()['stats']
        for key,n in [('all120',117),('url_excluded108',105)]:
            self.assertEqual(stats[key]['rc4_correct'],n)
            self.assertEqual(stats[key]['changed'],0)
            self.assertEqual(stats[key]['false_support'],0)
    def test_live_replay_and_controls(self):
        a=core.read_json(ROOT/'evidence/rc4/acquisition.json');r=core.read_json(ROOT/'evidence/rc4/result.json')
        cases,selected=inputs(a,r)
        self.assertEqual(len(cases),7)
        self.assertEqual(set(selected),{'switch-added','restore-added','sessions-added'})
        self.assertEqual([x['state'] for x in r['decisions']].count('review'),2)
        self.assertEqual([x['state'] for x in r['decisions']].count('unchanged'),2)
    def test_fail_closed(self):
        a=core.read_json(ROOT/'evidence/rc4/acquisition.json');r=core.read_json(ROOT/'evidence/rc4/result.json')
        c=core.read_json(ROOT/'evaluation/rc4/cases.json')['cases'][0]
        rule=core.read_json(ROOT/'evaluation/rc4/sources.json')['switch'];e=a['sources']['switch'];audit=a['audit']['switch']
        old,new=r['rows'][:2];day=date.fromisoformat(a['day'])
        def check(**kw):
            args=dict(case=c,rule=rule,evidence=e,audit=audit,old_result=old,new_result=new,history_ok=True,day=day);args.update(kw)
            self.assertNotEqual(decide(**args)[0],'candidate')
        check(history_ok=False);check(day=date(2027,2,1))
        check(audit=dict(audit,observed_stable='v9.9'))
        check(evidence=dict(e,retrieved_text_sha256='0'*64))
        check(new_result=dict(new,claim='内容改変'))
        bad=deepcopy(old);bad['model_a']['ids']=['unrelated:1'];check(old_result=bad)
        bad=deepcopy(old);bad['model_a']['status']=U;check(old_result=bad)
