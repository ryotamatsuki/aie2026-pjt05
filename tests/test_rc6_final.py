import unittest
from evaluation.rc6_final.live import extract,OLD,NEW
from evaluation.rc6_final.verify import propose
class FinalSourceTests(unittest.TestCase):
    def test_build_scope(self):
        x=extract(b'## Existing Dreaming data\n\nDreaming is removed from builds that include the retirement change. Builds that\ndo not include that change still support it.\n')
        self.assertEqual(x['claim'],NEW)
    def test_legacy(self):
        self.assertEqual(extract(b'## Existing Dreaming data\nDreaming is removed after stable `2026.12.15` and beta `2026.12.18-beta.1`.')['claim'],OLD)
    def test_unknown(self):
        with self.assertRaises(ValueError):extract(b'## Existing Dreaming data\nDreaming might work.')
    def test_unverified(self):
        with self.assertRaises(ValueError):propose({}, {}, {}, {'state':'review'})
