"""Review regressions. No network, paid calls or course material in fixtures."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from pptx import Presentation
from pjt05 import core, live
from pjt05.coverage import inventory

ROOT = Path(__file__).resolve().parents[1]


def replay():
    return core.read_json(ROOT / 'evidence/replay/git-research.json')


class ReviewTests(unittest.TestCase):
    def test_unresolved_sources_never_download(self):
        ledger = core.read_json(ROOT / 'topics/access.json')
        self.assertEqual(set(ledger), set(core.read_json(ROOT / 'topics/sources.json')['sources']))
        for topic in core.TOPICS:
            r = core.load_topic(ROOT / 'topics', topic)
            model = Mock()
            with patch.object(live, 'download') as network, self.assertRaises(ValueError):
                live.refresh_sources(r, model)
            network.assert_not_called()
            model.ask.assert_not_called()

    def test_only_approved_exact_url_and_robots(self):
        r = core.load_topic(ROOT / 'topics', 'git')
        url = r['sources']['book']['url']
        rule = dict(url=url, method='GET', terms='https://example.invalid/license',
                    decision='allow', reviewed='2026-01-01', expires='2099-01-01',
                    fallback='offline', permission_basis='synthetic test')
        model = Mock()
        model.ask.return_value = {'notes': ['test']}
        with patch.object(Path, 'read_text', return_value=json.dumps({'book': rule})):
            self.assertFalse(live.access_allowed('book', url + '?other=1'))
            with patch.object(live, 'download', side_effect=['User-agent: *\nAllow: /', '<p>test</p>']) as net:
                live.refresh_sources(r, model)
                self.assertEqual([call.args[0] for call in net.call_args_list],
                                 ['https://git-scm.com/robots.txt', url])
            with patch.object(live, 'download', return_value='User-agent: *\nDisallow: /') as net:
                with self.assertRaises(ValueError):
                    live.refresh_sources(r, model)
                self.assertEqual(net.call_count, 1)
        for key, value in [('permission_basis', ''), ('expires', '2000-01-02'), ('method', 'POST')]:
            with patch.object(Path, 'read_text', return_value=json.dumps({'book': dict(rule, **{key:value})})):
                self.assertFalse(live.access_allowed('book', url))

    def test_command_boundaries_and_model_override(self):
        record = core.load_topic(ROOT / 'topics', 'git')
        for n in (5, 8, 9, 15):
            card = core.plan_cards(record)[n-1]
            self.assertEqual(core.check_card(card, record)['status'], '支持される')
            bad = dict(card, claim=card['claim'].replace(' ', ''))
            self.assertEqual(core.check_card(bad, record)['status'], '確認できない')
            model = Mock()
            model.ask.return_value = {'checks':[dict(id=card['id'], status='支持される', reason='mock')]}
            self.assertEqual(core.check_cards([bad], record, model)[0]['status'], '確認できない')
        for bad in ['git switch -C a', 'git switch -ca', 'git switch -c A', 'git switch -c ａ']:
            self.assertNotEqual(core.normalize('git switch -c a'), core.normalize(bad))

    def test_history_scope(self):
        r = replay()
        card = r['generated_draft']['cards'][8]
        self.assertIn('HEAD', card['claim'])
        self.assertEqual(r['sources'][card['source_id']]['url'], 'https://git-scm.com/docs/git-log')
        self.assertIn('reachable from HEAD', core.read_json(ROOT/'topics/english.json')[card['claim']])

    def test_integrity_and_legacy(self):
        original = replay()
        self.assertEqual(core.draft_from_record(original)[1], original['generated_draft']['checks'])
        for edit in [lambda r:r['sources']['book'].update(notes=['野菜の栽培']),
                     lambda r:r['sources']['book'].update(version='new'),
                     lambda r:r['generated_draft'].update(model='replacement'),
                     lambda r:r['generated_draft']['checks'][0].update(reason='forged'),
                     lambda r:r['generated_draft']['cards'][0].update(claim='changed'),
                     lambda r:r['integrity'].update(policy='x')]:
            r = replay()
            edit(r)
            with self.assertRaises(ValueError):
                core.draft_from_record(r)
        with patch.object(core, 'CHECK_POLICY', 'next'), self.assertRaises(ValueError):
            core.validate_record(original, 'git')
        del original['integrity']
        self.assertTrue(all(c['status']=='確認できない' for c in core.draft_from_record(original)[1]))

    def test_exercise_from_input_reaches_review(self):
        r = core.load_topic(ROOT / 'topics', 'git')
        text = 'git status は変更を自動送信する。'
        r['cards'][4]['exercise'] = text
        core.seal(r)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            core.write_json(folder/'input.json',r)
            subprocess.run([sys.executable,'-m','pjt05','git','--public-demo',
                            '--record',str(folder/'input.json'),'--output',tmp],check=True,cwd=ROOT)
            facts = core.read_json(folder/'git-factcheck.json')
            data = core.read_json(folder/facts['rendered_review'])
            self.assertFalse(facts['distribution_ready'])
            self.assertIn(text,(folder/'git-review.html').read_text(encoding='utf-8'))
            self.assertTrue(any(x['slide']==7 and x['text']==text and x['status']=='確認できない'
                                for x in data['items']))

    def test_rendered_injections(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            opt = ['--template',os.environ['PJT05_TEST_TEMPLATE']] if os.getenv('PJT05_TEST_TEMPLATE') else ['--public-demo']
            subprocess.run([sys.executable,'-m','pjt05','git',*opt,'--speaker-notes',
                            '--record','evidence/replay/git-research.json','--output',tmp],check=True,cwd=ROOT)
            path = folder/'git.pptx'
            m = core.read_json(folder/'git-claim-map.json')
            deck = Presentation(path)
            slide = deck.slides[6]
            next(s for s in slide.shapes if s.has_text_frame and '編集直後' in s.text).text='git status は変更を自動送信する。'
            slide.notes_slide.notes_text_frame.add_paragraph().text='誤ったノート'
            next(s.table for s in deck.slides[1].shapes if s.has_table).cell(0,0).text='誤った表'
            chart = next(s.chart for sl in deck.slides for s in sl.shapes if s.has_chart)
            chart._chartSpace.xpath('.//c:v')[0].text='99999'
            deck.save(path)
            report = inventory(path,m)
            self.assertFalse(report['distribution_ready'])
            for text in ['自動送信','誤ったノート','誤った表','99999']:
                self.assertTrue(any(text in x['text'] and x['status']=='確認できない'
                                    and x['location'] and x['reason'] for x in report['items']),text)
            next(s for s in slide.shapes if s.name=='claim:git-05').text='誤った本文'
            deck.save(path)
            with self.assertRaises(ValueError):
                inventory(path,m)
