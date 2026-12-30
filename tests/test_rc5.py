from unittest import TestCase
from pjt05.compare import selection,validate_audit,plan_digest

class ApprovalTest(TestCase):
    def test_selection_bound_and_nonempty(self):
        bound={'schema_version':1,'deck_sha256':'a','map_sha256':'b','evidence_sha256':'c','plan_sha256':'d'}
        self.assertEqual(selection(dict(bound,selected=['a']),bound,['a']),['a'])
        for value in ([],['b'],['a','a'],'a',[{}]):
            with self.assertRaises(ValueError):selection(dict(bound,selected=value),bound,['a'])
        for key in bound:
            with self.assertRaises(ValueError):selection(dict(bound,selected=['a']) | {key:'changed'},bound,['a'])
    def test_audit_requires_full_coverage_and_exact_claim(self):
        m={'topic':'git','claims':{'git-01':{'claim':'old','pptx':{'slide_number':2}}}}
        row={'slide':2,'claim_id':'git-01','claim':'old','state':'unchanged','sources':[{'url':'https://git-scm.com/docs','locator':'DESCRIPTION'}]}
        a={'topic':'git','checked_date':'2026-12-30','slides':[{'slide':1},row]}
        self.assertEqual(set(validate_audit(a,m,2)),{1,2})
        for invalid in ([row],[{'slide':1},dict(row,claim='new')],[{'slide':1},dict(row,sources=[])]):
            with self.assertRaises(ValueError):validate_audit(dict(a,slides=invalid),m,2)
    def test_digest_binds_plan(self):
        self.assertEqual(plan_digest({'a':1,'b':2}),plan_digest({'b':2,'a':1}))
        self.assertNotEqual(plan_digest({'a':1}),plan_digest({'a':2}))

    def test_document_family_not_current_proof(self):
        from evaluation.rc5_live import family
        u='https://git-scm.com/docs/git-switch'
        self.assertTrue(family(u,u+'/2.44.0'))
        self.assertTrue(family(u,u+'.html'))
        self.assertFalse(family(u,u+'-other'))
        self.assertFalse(family(u,'https://evil.example/docs/git-switch'))
