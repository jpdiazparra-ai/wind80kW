"""The global visual theme never alters amounts, identifiers or category palettes."""
import json
import re
import unittest
import numpy as np
import plotly.graph_objects as go
from minimal_theme import minimal_html,neutral_css,neutral_figure,neutral_colors
from project_category_colors import category_palette
from project_flow_view import build_flow_html,flow_payload
from project_gantt_view import build_gantt_html
from tests.test_project_flow import fixture_flow

class MinimalThemeTests(unittest.TestCase):
    def test_css_tokens_preserve_selectors_alpha_and_source_urls(self):
        css='#cad-analysis{color:#008080;background:rgba(12,40,80,.5);background-image:url("photo.svg#abc")}@media(max-width:600px){#abc{border:1px solid #ae3}}'
        result=neutral_css(css)
        self.assertIn('#cad-analysis{',result);self.assertIn('#abc{',result)
        self.assertIn('url("photo.svg#abc")',result);self.assertRegex(result,r',\s*\.5\)')
        self.assertNotIn('color:#008080',result)
        self.assertEqual(neutral_css(result),result)
        variables=neutral_css(':root{--teal:#008080;--blue:#003366}p{color:var(--teal);background:green}')
        self.assertIn('--teal:',variables);self.assertIn('--blue:',variables);self.assertIn('var(--teal)',variables)

    def test_plotly_colors_change_on_a_copy_but_values_and_text_stay_exact(self):
        fig=go.Figure(go.Bar(x=['#008080','green'],y=[12085.6,0],marker_color=np.array(['#0066ff','#ff6600'])))
        fig.update_layout(title='red cost #ff0000')
        before=fig.to_json();neutral=neutral_figure(fig)
        self.assertEqual(fig.to_json(),before)
        self.assertEqual(list(neutral.data[0].x),['#008080','green'])
        np.testing.assert_array_equal(neutral.data[0].y,fig.data[0].y)
        self.assertEqual(neutral.layout.title.text,'red cost #ff0000')
        self.assertEqual(len(set(neutral.data[0].marker.color)),2)
        for color in neutral.data[0].marker.color:
            self.assertEqual(color[1:3],color[3:5]);self.assertEqual(color[3:5],color[5:7])

    def test_html_keeps_json_and_material_colors_but_neutralizes_interface(self):
        raw='<!doctype html><html><head><style>#cad{color:#00ff00}</style></head><body><div style="background:#00ff00">USD 66150.6696</div><script type="application/json" id="source">{"price":66150.6696,"material":"#00ff00"}</script></body></html>'
        result=minimal_html(raw)
        self.assertIn('"material":"#00ff00"',result);self.assertIn('USD 66150.6696',result)
        self.assertNotIn('background:#00ff00',result)
        self.assertEqual(result.count('<script data-minimal-theme-runtime>'),1)
        self.assertEqual(minimal_html(result),result)

    def test_explicit_color_exceptions_and_report_runtime_are_preserved(self):
        raw='<html><head><style data-preserve-colors>.selected{background:#fceff0}</style></head><body><i data-preserve-color style="background:#2457A6"></i></body></html>'
        result=minimal_html(raw,preserve_charts=True)
        self.assertIn('<html data-preserve-chart-colors>',result)
        self.assertIn('background:#2457A6',result)
        self.assertIn('background:#fceff0',result)
        self.assertEqual(minimal_html(result,preserve_charts=True),result)
        stale='<html><head><script data-minimal-theme-runtime>OLD_THEME</script></head><body></body></html>'
        self.assertNotIn('OLD_THEME',minimal_html(stale))

    def test_flow_and_gantt_retain_the_exact_category_palette_and_values(self):
        data=fixture_flow();flow=build_flow_html(flow_payload(data));gantt=build_gantt_html(data)
        payload=json.loads(re.search(r'<script type="application/json" id="flow-data">(.*?)</script>',flow,re.S)[1])
        timeline=json.loads(re.search(r'<script id="gantt-data" type="application/json">(.*?)</script>',gantt,re.S)[1])
        self.assertEqual(payload['categoryColors'],category_palette())
        self.assertEqual(timeline['categoryColors'],category_palette())
        self.assertEqual(payload['base'],data['base'])
        self.assertIn('data-minimal-theme-runtime',flow)

if __name__=='__main__':unittest.main()
