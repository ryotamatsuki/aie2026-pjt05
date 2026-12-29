from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pptx import Presentation

from pjt05.core import TOPICS, check_card, compose_cards, load_topic, plan_cards, read_json


from pjt05.live import refresh_sources


ROOT = Path(__file__).resolve().parents[1]


class StubGemini:
    def ask(self, instruction, data):
        if isinstance(data, list):
            return {'cards': data}
        return {'status': '支持される', 'reason': '入力要点を参照。'}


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

    def test_llm_stage_contract(self):
        llm = StubGemini()
        record = load_topic(ROOT / 'topics', 'agents')
        cards = plan_cards(record)
        self.assertEqual(compose_cards(cards, llm), cards)
        result = check_card(cards[0], record, llm)
        self.assertEqual(result['status'], '支持される')
        self.assertTrue(result['url'].startswith('https://'))


    def test_partial_research_keeps_recorded_date_for_unavailable_source(self):
        record = load_topic(ROOT / 'topics', 'git')
        captured = record['sources']['git']['retrieved_at']
        with patch('pjt05.live.get_page', side_effect=[ValueError('robots blocked')] + ['public page'] * (len(record['sources']) - 1)):
            with patch.object(StubGemini, 'ask', return_value={'notes': ['公開一次資料の要点。']}):
                refresh_sources(record, StubGemini())
        self.assertEqual(record['sources']['git']['retrieved_at'], captured)
        self.assertEqual(record['sources']['git']['refresh_status'], '保存済み要点を利用')
        self.assertEqual(record['sources']['book']['refresh_status'], '再取得済み')


if __name__ == '__main__':
    unittest.main()
