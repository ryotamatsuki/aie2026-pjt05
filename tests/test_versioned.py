import unittest
from datetime import date
from hashlib import sha1,sha256
from pathlib import Path
from copy import deepcopy
from pjt05 import versioned,core

class VersionedTests(unittest.TestCase):
    def test_fail_closed(self):
        rule=core.read_json(Path('evaluation/rc3/roadmap/versioned-sources.json'))['git-new']
        data=b'line\n'*100
        rule.update(blob_sha=sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest(),content_sha256=sha256(data).hexdigest())
        day=date(2026,12,30)
        self.assertEqual(versioned.checked_evidence(rule,data,day,method='fixture')['version'],'v2.23.0')
        for change in ({'decision':'deny'},{'allow_llm':True},{'ref':'main'},{'path':'../README'},{'expires':'2026-12-29'},{'spans':[[1,101]]}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                versioned.checked_evidence(dict(rule,**change),data,day,method='fixture')
        with self.assertRaises(ValueError):
            versioned.checked_evidence(rule,data+b'x',day,method='fixture')
    def test_permission_precedes_api(self):
        r=core.read_json(Path('evaluation/rc3/roadmap/versioned-sources.json'))['git-new']
        client=versioned.Contents()
        with self.assertRaises(ValueError):
            client.fetch(dict(r,decision='deny'),date(2026,12,30))
        self.assertEqual(client.calls,0)
