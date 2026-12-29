from pathlib import Path
import tempfile
import unittest
from pjt05.core import read_json, check_card
from scripts.verify_o6_demo import year_fixture, ROOT


class O6DemoTests(unittest.TestCase):
    def test_year_metadata_fixture_is_derived_from_saved_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'year'
            old,new,stamp=year_fixture(d)
            record=read_json(d/'record.json')
            original=read_json(ROOT/'evidence/replay/git-research.json')
            self.assertEqual(stamp,original['sources']['book']['retrieved_at'])
            self.assertIn(str(int(stamp[:4])-1)+'年',old)
            self.assertIn(stamp[:4]+'年',new)
            self.assertIn('検証用',record['sources']['o6-year-fixture']['locator'])
            card=next(x for x in record['generated_draft']['cards'] if x['id']=='git-03')
            self.assertEqual(check_card(dict(card,slide=5),record)['status'],'支持されない')
            self.assertEqual(check_card(dict(card,slide=5,claim=new),record)['status'],'支持される')
            self.assertEqual(check_card(dict(card,slide=5,claim='不明な別の主張'),record)['status'],'確認できない')
            self.assertEqual(original['sources']['book'],record['sources']['book'])
            self.assertEqual([x for x in original['cards'] if x['id']!='git-03'],
                             [x for x in record['cards'] if x['id']!='git-03'])


if __name__=='__main__':
    unittest.main()
