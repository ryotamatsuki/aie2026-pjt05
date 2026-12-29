from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pptx import Presentation

from pjt05.core import TOPICS, check_card, check_cards, compose_cards, draft_from_record, load_topic, plan_cards, read_json, write_json


from pjt05.live import Gemini, refresh_sources


ROOT = Path(__file__).resolve().parents[1]


class StubGemini:
    def ask(self, instruction, data, *, schema=None):
        if isinstance(data, list):
            return {'cards': data}
        return {'status': '支持される', 'reason': '入力要点を参照。', 'note_index': 1}


class PipelineTests(unittest.TestCase):
    def test_output_replay_and_shape_links(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'first'
            later = Path(temp) / 'replay'
            template = os.environ.get('PJT05_TEST_TEMPLATE')
            option = ['--template', template] if template else ['--public-demo']
            for topic in TOPICS:
                subprocess.run([sys.executable, '-m', 'pjt05', topic, *option,
                                '--output', str(output)], cwd=ROOT, check=True, capture_output=True)
                subprocess.run([sys.executable, '-m', 'pjt05', topic, *option,
                                '--record', str(output / f'{topic}-research.json'),
                                '--output', str(later)], cwd=ROOT, check=True, capture_output=True)
                p = Presentation(output / f'{topic}.pptx')
                self.assertEqual(len(p.slides), 30)
                self.assertTrue(any(shape.has_table for shape in p.slides[1].shapes))
                for slide in list(p.slides)[2:-1]:
                    self.assertEqual(sum(s.name.startswith('claim:') for s in slide.shapes), 1)
                    self.assertTrue(any(run.hyperlink.address for shape in slide.shapes
                                        if shape.has_text_frame for para in shape.text_frame.paragraphs
                                        for run in para.runs))
                for kind in ('sources', 'factcheck', 'research'):
                    self.assertEqual(read_json(output / f'{topic}-{kind}.json'),
                                     read_json(later / f'{topic}-{kind}.json'))
                report = (output / f'{topic}-review.html').read_text(encoding='utf-8')
                self.assertEqual(report, (later / f'{topic}-review.html').read_text(encoding='utf-8'))
                self.assertEqual(report.count('<article id="slide-'), 30)
                claim_map = read_json(output / f'{topic}-claim-map.json')
                facts = read_json(output / f'{topic}-factcheck.json')['claims']
                replay_map = read_json(later / f'{topic}-claim-map.json')
                self.assertEqual(claim_map['deck_id'], p.core_properties.identifier)
                self.assertNotEqual(claim_map['deck_id'], replay_map['deck_id'])
                self.assertEqual({k:v for k,v in claim_map.items() if k != 'deck_id'},
                                 {k:v for k,v in replay_map.items() if k != 'deck_id'})
                self.assertEqual(claim_map['schema_version'], 1)
                self.assertEqual(len(claim_map['claims']), len(facts))
                for fact in facts:
                    item = claim_map['claims'][fact['claim_id']]
                    ref = item['pptx']
                    slide = p.slides[ref['slide_number'] - 1]
                    self.assertEqual(ref['slide_id'], slide.slide_id)
                    self.assertEqual(item['evidence']['url'], fact['url'])
                    self.assertEqual(item['evidence']['locator'], fact['locator'])
                    for role, element in ref['elements'].items():
                        found = next(s for s in slide.shapes if s.shape_id == element['shape_id'])
                        self.assertEqual(found.name, element['shape_name'])
                        self.assertEqual(sha256(found.text.encode()).hexdigest(), element['text_sha256'])
                        if role == 'claim':
                            self.assertEqual(found.text, fact['claim'])
                        elif role == 'source':
                            self.assertEqual(found.text_frame.paragraphs[0].runs[0].hyperlink.address, fact['url'])
                for first, second in zip(p.slides, Presentation(later / f'{topic}.pptx').slides, strict=True):
                    self.assertEqual(first.slide_layout.name, second.slide_layout.name)
                    self.assertEqual([s.text for s in first.shapes if s.has_text_frame],
                                     [s.text for s in second.shapes if s.has_text_frame])

    def test_judgement_states(self):
        record = load_topic(ROOT / 'topics', 'git')
        card = plan_cards(record)[0]
        self.assertEqual(check_card(card, record)['status'], '支持される')
        source = record['sources'][card['source_id']]
        source['contradicts'] = ['Gitは履歴を扱えない。']
        negative = dict(card, claim='Gitは履歴を扱えない。')
        self.assertEqual(check_card(negative, record)['status'], '支持されない')
        self.assertEqual(check_card(dict(card, source_id='missing'), record)['status'], '確認できない')
        self.assertEqual(check_card(dict(card, claim='Gitは架空の機能を持つ。'), record)['status'], '確認できない')


    def test_batched_verdicts_are_matched_by_id(self):
        record = load_topic(ROOT / 'topics', 'git')
        cards = plan_cards(record)[:2]
        class ReverseVerifier:
            def ask(self, instruction, data, *, schema=None):
                return {'checks': [
                    {'id': data[1]['id'], 'status': '支持されない', 'reason': '反証あり', 'note_index': 1},
                    {'id': data[0]['id'], 'status': '支持される', 'reason': '根拠あり', 'note_index': 1},
                ]}
        self.assertEqual([c['status'] for c in check_cards(cards, record, ReverseVerifier())],
                         ['支持される', '支持されない'])
        self.assertTrue(all(c['status'] == '確認できない' for c in check_cards(cards, record, StubGemini())))


    def test_llm_stage_contract(self):
        llm = StubGemini()
        record = load_topic(ROOT / 'topics', 'agents')
        cards = plan_cards(record)
        self.assertEqual(compose_cards(cards, llm), cards)
        result = check_card(cards[0], record, llm)
        self.assertEqual(result['status'], '支持される')
        self.assertTrue(result['url'].startswith('https://'))


    def test_replay_preserves_llm_wording_and_review_status(self):
        record = load_topic(ROOT / 'topics', 'git')
        cards, checks = draft_from_record(record)
        cards[0] = dict(cards[0], claim='モデルが書き換えた未確認の事実。 <script>')
        checks[0] = check_card(cards[0], record)
        record['generated_draft'] = {'cards': cards, 'checks': checks, 'model': 'test'}
        from pjt05.core import seal
        seal(record)
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            record_path = directory / 'record.json'
            write_json(record_path, record)
            output = directory / 'output'
            subprocess.run([sys.executable, '-m', 'pjt05', 'git', '--public-demo',
                            '--record', str(record_path), '--output', str(output)],
                           cwd=ROOT, check=True, capture_output=True)
            result = read_json(output / 'git-factcheck.json')
            self.assertEqual(result['needs_review'][0], checks[0])
            claim_map = read_json(output / 'git-claim-map.json')
            self.assertIn('review', claim_map['claims'][cards[0]['id']]['pptx']['elements'])
            html = (output / 'git-review.html').read_text(encoding='utf-8')
            self.assertIn('href="#slide-3"', html)
            self.assertIn('id="slide-3"', html)
            self.assertIn(checks[0]['reason'], html)
            self.assertIn('&lt;script&gt;', html)
            self.assertNotIn('<script>', html)
            self.assertIn(f'href="{checks[0]["url"]}"', html)

            self.assertEqual(read_json(output / 'git-run.json')['api_calls'], 0)
            self.assertIn(cards[0]['claim'], [shape.text for shape in
                          Presentation(output / 'git.pptx').slides[2].shapes if shape.has_text_frame])
            record['generated_draft']['checks'][0]['claim'] = '別の主張'
            with self.assertRaisesRegex(ValueError, '一致しません'):
                draft_from_record(record)


    def test_temporary_gemini_errors_retry_within_request_budget(self):
        endpoint = 'https://generativelanguage.googleapis.com'
        unavailable = HTTPError(endpoint, 503, 'Unavailable', {}, BytesIO(b'{}'))
        limited = HTTPError(endpoint, 429, 'Rate limit', {}, BytesIO(
            b'{"error":{"details":[{"retryDelay":"2s"}]}}'))
        with patch.dict(os.environ, {'GEMINI_API_KEY': 'test-placeholder'}):
            client = Gemini('test-model', 3)
        with patch('pjt05.live.build_opener') as opener, patch('pjt05.live.sleep') as pause:
            opener.return_value.open.side_effect = [unavailable, limited, BytesIO(b'{"ok": true}')]
            self.assertEqual(client._send(Request(endpoint)), {'ok': True})
        self.assertEqual(client.calls, 3)
        self.assertEqual([call.args[0] for call in pause.call_args_list], [6, 3])


    def test_partial_research_keeps_recorded_date_for_unavailable_source(self):
        record = load_topic(ROOT / 'topics', 'git')
        captured = record['sources']['git']['retrieved_at']
        with patch('pjt05.live.access_allowed', return_value=True), patch('pjt05.live.get_page', side_effect=[ValueError('robots blocked')] + ['public page'] * (len(record['sources']) - 1)):
            with patch.object(StubGemini, 'ask', return_value={'notes': ['公開一次資料の要点。']}):
                refresh_sources(record, StubGemini())
        self.assertEqual(record['sources']['git']['retrieved_at'], captured)
        self.assertEqual(record['sources']['git']['refresh_status'], '保存済み要点を利用')
        self.assertEqual(record['sources']['book']['refresh_status'], '再取得済み')


if __name__ == '__main__':
    unittest.main()
