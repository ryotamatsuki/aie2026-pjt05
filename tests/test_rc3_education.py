from pathlib import Path
import unittest
from evaluation.rc3_education import candidate,baseline_rows
from pjt05 import core
class EducationTests(unittest.TestCase):
    def test_draft_is_not_approval(self):
        r=core.read_json(Path('evidence/replay/git-research.json'))
        b=baseline_rows(r)
        rows=[dict(id=c['id'],exercise='操作を比較する。',check='どの操作を選ぶか。',cue='根拠を確認して説明する。',answer='出典を確認して説明する。') for c in b]
        c=candidate(r,rows,'C')
        cards,checks=core.draft_from_record(c)
        self.assertEqual(checks,r['generated_draft']['checks'])
        self.assertEqual([x['claim'] for x in cards],[x['claim'] for x in r['generated_draft']['cards']])
        self.assertFalse(c['education_pilot']['distribution_ready'])
        with self.assertRaises(ValueError):candidate(r,rows[:-1],'C')
        a=candidate(r,[dict(x,claim='比較用の本文案。') for x in rows],'A')
        self.assertTrue(all(x['status']==core.STATUSES[2] for x in core.draft_from_record(a)[1]))
