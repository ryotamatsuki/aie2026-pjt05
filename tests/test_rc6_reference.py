import unittest
from pjt05.reference import bind

class ReferenceTest(unittest.TestCase):
    def setUp(self):
        self.i={'pdf_sha256':'hash','pages':[{'page':1,'needs_visual_review':True},{'page':2,'needs_visual_review':False}]}
        self.r={'topic':'git','cards':[{'id':'git-01'},{'id':'git-02'}]}
        self.m={'pdf_sha256':'hash','topic':'git','pages':[{'page':1,'state':'mapped','cards':['git-01'],'reason':'topic association'},{'page':2,'state':'gap','cards':[],'reason':'omission'}],'supplemental_cards':{'git-02':'request'}}
    def test_gap_not_support(self):
        a=bind(self.i,self.m,self.r)
        self.assertEqual(a['dispositions'],{'mapped':1,'gap':1})
        self.assertFalse(a['distribution_ready'])
        self.assertEqual(a['visual_review_pages'],[1])
    def test_hash(self):
        with self.assertRaises(ValueError):bind(self.i,dict(self.m,pdf_sha256='changed'),self.r)
    def test_missing_page(self):
        with self.assertRaises(ValueError):bind(self.i,dict(self.m,pages=self.m['pages'][:1]),self.r)
    def test_duplicate_page(self):
        with self.assertRaises(ValueError):bind(self.i,dict(self.m,pages=self.m['pages'][:1]*2),self.r)
    def test_invalid_target(self):
        self.m['pages'][0]['cards']=['other']
        with self.assertRaises(ValueError):bind(self.i,self.m,self.r)
    def test_unmapped_card(self):
        with self.assertRaises(ValueError):bind(self.i,dict(self.m,supplemental_cards={}),self.r)
    def test_gap_cannot_hide_card(self):
        self.m['pages'][1]['cards']=['git-02']
        with self.assertRaises(ValueError):bind(self.i,self.m,self.r)
