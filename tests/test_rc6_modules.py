import unittest
from pjt05.modules import relationships
from pjt05.compare import selection
class TestRC6Modules(unittest.TestCase):
    def test_external_not_package_part(self):
        self.assertEqual(relationships('ppt/slides/_rels/slide1.xml.rels',b'<Relationships><Relationship Target="../slideLayouts/slideLayout1.xml"/><Relationship Target="https://example.com" TargetMode="External"/></Relationships>'),['ppt/slideLayouts/slideLayout1.xml'])
    def test_stale_selection(self):
        with self.assertRaises(ValueError):selection({'base':'old','selected':['x']},{'base':'new'},['x'])
    def test_unavailable_selection(self):
        with self.assertRaises(ValueError):selection({'base':'new','selected':['x']},{'base':'new'},['y'])
