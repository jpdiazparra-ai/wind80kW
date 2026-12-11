"""The capital entry point opens the current project without the retired calendar."""
import unittest
from streamlit.testing.v1 import AppTest


class CalendarEntryTests(unittest.TestCase):
    def test_capital_opens_project_without_loading_retired_sources_or_panels(self):
        app=AppTest.from_string('''
import streamlit as st
import analysis_option as analysis
import capital_calendar_view as calendar
import project_flow_view as project
st.session_state['option4_view']='capital'
def retired(*args,**kwargs):raise AssertionError('Retired calendar must not load')
def current(nonce):st.session_state['project_nonce']=nonce;st.markdown('CURRENT_PROJECT')
from unittest.mock import patch
with patch.object(calendar,'load_direct_costos',retired), patch.object(analysis,'load_workbook',retired), patch.object(analysis,'render_workbook_analysis',retired), patch.object(project,'render_project_flow',current):
 analysis.render_analysis_option(731,lambda *args,**kwargs:None)
''').run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['project_nonce'],731)
        self.assertFalse(app.tabs)
        self.assertTrue(any(m.value=='CURRENT_PROJECT' for m in app.markdown))

    def test_project_simulation_selection_remains_available(self):
        app=AppTest.from_string('''
import streamlit as st
import capital_calendar_view as calendar
import project_flow_view as project
from tests.test_project_flow import fixture_flow
project.load_project_flow=lambda nonce:fixture_flow()
calendar.render_direct_calendar(0)
''',default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertNotIn('Calendario actual · Costos',[t.label for t in app.tabs])
        app.button_group(key='project_flow_risk_method').set_value(['Monte Carlo'])
        app.radio(key='project_flow_monte_carlo_preset').set_value('Tensión').run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key='project_flow_monte_carlo_preset').value,'Tensión')


if __name__=='__main__':unittest.main()
