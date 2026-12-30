import unittest
from pjt05.full_audit import bind,fingerprint
class TestFullAudit(unittest.TestCase):
 def setUp(self):
  self.r={'id':'a','text':'2026','status':'確認できない'};self.c={'deck_sha256':'x','items':[self.r]}
  self.d={'a':{'fingerprint':fingerprint(self.r),'decision':'supported','reason':'確認','evidence':'https://example.org'}}
 def test_preserve(self):
  r=bind(self.c,self.d);self.assertEqual(r['rows'][0]['original']['status'],'確認できない');self.assertFalse(r['distribution_ready'])
 def test_mutation(self):
  self.r['text']='2027'
  with self.assertRaises(ValueError):bind(self.c,self.d)
 def test_missing(self):
  with self.assertRaises(ValueError):bind(self.c,{})
 def test_evidence(self):
  self.d['a'].pop('evidence')
  with self.assertRaises(ValueError):bind(self.c,self.d)
