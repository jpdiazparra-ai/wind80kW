"""Navigation labels remain descriptive and clicks preserve stable routing keys."""
import unittest
from streamlit.testing.v1 import AppTest


class NavigationTests(unittest.TestCase):
    def test_all_five_destinations_keep_their_callbacks(self):
        app=AppTest.from_string('''
import streamlit as st
from dashboard_navigation import render_dashboard_primary_navigation
from analysis_option import VIEWS
st.session_state.setdefault('selected','capital')
def choose(value):st.session_state['selected']=value
render_dashboard_primary_navigation(VIEWS,st.session_state['selected'],choose,'test',variant='secondary')
''').run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.button),5)
        self.assertIn('QUÉ PUEDES CONSULTAR',' '.join(h.proto.body for h in app.get('html')))
        for i,value in [(4,'valuation80'),(1,'technical'),(2,'pmo'),(3,'valuation'),(0,'capital')]:
            app.button(key=f'test_{i}').click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state['selected'],value)
            self.assertEqual(app.button(key=f'test_{i}').label,'Vista abierta')


if __name__=='__main__':unittest.main()
