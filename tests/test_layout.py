from pathlib import Path
import unittest
from unittest.mock import patch

from pptx import Presentation
from pptx.util import Pt

from pjt05 import layout
from pjt05.review import passage_links, section_link


def slide(text):
    deck = Presentation()
    page = deck.slides.add_slide(deck.slide_layouts[6])
    shape = page.shapes.add_textbox(Pt(100), Pt(90), Pt(340), Pt(40))
    shape.name = 'claim:git-01'
    shape.text = text
    shape.text_frame.paragraphs[0].runs[0].font.size = Pt(24)
    return deck, shape


class LayoutTests(unittest.TestCase):
    def test_repair_preserves_manual_text_and_restores_matching_format(self):
        source, approved = slide('元の本文')
        deck, edited = slide('講師が直した本文')
        edited.left = Pt(130)
        finding = [{'slide': 1, 'shape_ids': [edited.shape_id]}]
        self.assertEqual(layout.restore(deck, source, finding), [])
        self.assertEqual(edited.left, Pt(130))
        self.assertEqual(edited.text, '講師が直した本文')

        deck, moved = slide('元の本文')
        moved.left = Pt(130)
        run = moved.text_frame.paragraphs[0].runs[0]
        run.font.size = Pt(38)
        run.hyperlink.address = 'https://example.com'
        self.assertEqual(len(layout.restore(deck, source, finding)), 1)
        self.assertEqual(moved.left, approved.left)
        self.assertEqual(run.font.size, Pt(24))
        self.assertEqual(run.hyperlink.address, 'https://example.com')
        self.assertEqual(moved.text, '元の本文')
        moved.name = 'claim:agents-01'
        self.assertFalse(layout.compatible(deck, source))

    def test_visual_empty_region_and_missing_rendered_text(self):
        source, approved = slide('根拠のある長い本文')
        deck, moved = slide('根拠のある長い本文')
        moved.top = Pt(190)
        visible = layout.Page(Path('reference.png'), [(100, 95, 160, 115, approved.text)], 720, 540)
        missing = layout.Page(Path('candidate.png'), [], 720, 540)
        with patch.object(layout, 'raster_difference', return_value=.02):
            findings, differences = layout.inspection(deck, [missing], source, [visible])
        self.assertGreater(differences[0], 0)
        self.assertEqual({f['kind'] for f in findings}, {'overflow', 'blank_space', 'template_deviation'})

    def test_evidence_links_only_target_present_anchors(self):
        links = passage_links(3, ['n1', 'n8'], {'n1'})
        self.assertIn('href="#slide-3-evidence-n1"', links)
        self.assertNotIn('href="#slide-3-evidence-n8"', links)
        self.assertIn('#_description', section_link({'url': 'https://git-scm.com/docs/git-switch'}))
        self.assertEqual(section_link({'url': 'javascript:alert(1)#anchor'}), '')
