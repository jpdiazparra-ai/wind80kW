"""Capacity navigation keeps each destination under its corresponding project."""
import unittest
from streamlit.testing.v1 import AppTest


class NavigationTests(unittest.TestCase):
    def test_80kw_only_exposes_capital_and_investment(self):
        app = AppTest.from_string('''
import streamlit as st
from dashboard_navigation import render_dashboard_primary_navigation
import analysis_option as analysis
from unittest.mock import patch
st.session_state.setdefault('option4_view', 'capital')
with patch.object(analysis, 'render_analysis_destination'):
    analysis.render_analysis_option(0, render_dashboard_primary_navigation)
''', default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.button), 2)
        html = ' '.join(h.proto.body for h in app.get('html') if not h.proto.body.startswith('<style>'))
        self.assertIn('QUÉ PUEDES CONSULTAR', html)
        self.assertNotIn('10 kW', html)
        for i, value in [(1, 'valuation80'), (0, 'capital')]:
            app.button(key=f'option4_subnav_{i}').click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state['option4_view'], value)
            self.assertEqual(app.button(key=f'option4_subnav_{i}').label, 'Vista abierta')

    def test_10kw_parent_routes_the_three_moved_views(self):
        app = AppTest.from_string('''
import ast
from pathlib import Path
from unittest.mock import patch
import streamlit as st
import analysis_option as analysis
from dashboard_navigation import render_dashboard_primary_navigation
source = ast.parse(Path('app.py').read_text())
node = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == 'render_inputs_estado_actual_dashboard')
exec(compile(ast.Module(body=[node], type_ignores=[]), 'app.py', 'exec'))
data_refresh_nonce = 731
def render_inputs_contexto_block(): st.write('TECHNOLOGY_10')
def workbook(view, nonce): st.write('DESTINATION_' + view + '_' + str(nonce))
def investment(nonce): st.write('DESTINATION_valuation_' + str(nonce))
with patch.object(analysis, 'render_workbook_analysis', workbook), patch.object(analysis, 'render_valuation10', investment):
    render_inputs_estado_actual_dashboard()
''', default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.button), 5)
        for i, value in [(2, 'technical'), (3, 'pmo'), (4, 'valuation')]:
            app.button(key=f'inputs_estado_subnav_{i}').click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state['inputs_estado_actual_subbloque_sel'], value)
            self.assertIn('DESTINATION_' + value + '_731', [m.value for m in app.markdown])
            self.assertEqual(app.button(key=f'inputs_estado_subnav_{i}').label, 'Vista abierta')
        html = ' '.join(h.proto.body for h in app.get('html') if not h.proto.body.startswith('<style>'))
        self.assertIn('SUB BLOQUE 5', html)
        self.assertNotIn('80 kW', html)


if __name__ == '__main__':
    unittest.main()
