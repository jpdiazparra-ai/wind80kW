import json
import re
import unittest
from pathlib import Path
from project_category_colors import category_color,category_palette
from project_flow_view import flow_payload,build_flow_html
from project_gantt_view import build_gantt_html
from tests.test_project_flow import fixture_flow

class CategoryColorsTests(unittest.TestCase):
    def test_named_palette_stays_stable_when_sorted_filtered_or_accents_change(self):
        p=category_palette();self.assertEqual(len(p),14);self.assertEqual(len(set(p.values())),14)
        self.assertEqual(category_color('Gestión'),'#2457A6');self.assertEqual(category_color('  GESTION  '),'#2457A6');self.assertEqual(category_color('Compras'),'#C34F4A')
        self.assertTrue(all(re.fullmatch(r'#[0-9A-F]{6}',c) for c in p.values()))
        for name in reversed(list(p)):self.assertEqual(category_color(name),p[name])
    def test_every_project_document_embeds_the_same_named_mapping(self):
        data=fixture_flow();flow=flow_payload(data);self.assertEqual(flow['categoryColors'],category_palette())
        html=build_gantt_html(data);g=json.loads(re.search(r'<script id="gantt-data" type="application/json">(.*?)</script>',html,re.S)[1]);self.assertEqual(g['categoryColors'],flow['categoryColors'])
        for html in [html,build_flow_html(flow)]:
            self.assertTrue('function categoryColor(name)' in html)
            self.assertFalse('__CATEGORY_HELPERS__' in html)

if __name__=='__main__':unittest.main()
