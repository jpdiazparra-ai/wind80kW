"""The calendar entry point stays independent from the legacy workbook loader."""
import json
import re
import unittest
from streamlit.testing.v1 import AppTest


class CalendarEntryTests(unittest.TestCase):
    def test_legacy_panels_only_belong_to_current_calendar_and_risk_settings_are_independent(self):
        app=AppTest.from_string('''
import streamlit as st
import analysis_option as analysis
import capital_calendar_view as view
import project_flow_view as project
from tests.test_project_flow import fixture_flow
from tests.test_direct_calendar import source
project.load_project_flow=lambda nonce:fixture_flow()
view.load_direct_costos=lambda nonce:source()
analysis.render_workbook_analysis=lambda *args:st.markdown('LEGACY_MILESTONES_MARKER')
st.session_state['option4_view']='capital'
analysis.render_analysis_option(0,lambda *args,**kwargs:None)
''',default_timeout=30).run()
        self.assertFalse(app.exception)
        current=next(t for t in app.tabs if t.label=='Calendario actual · Costos')
        project=next(t for t in app.tabs if t.label=='Flujos del proyecto · mensual y semanal')
        self.assertTrue(any(m.value=='LEGACY_MILESTONES_MARKER' for m in current.markdown))
        self.assertFalse(any(m.value=='LEGACY_MILESTONES_MARKER' for m in project.markdown))
        app.button_group(key='project_flow_risk_method').set_value(['Monte Carlo'])
        app.radio(key='project_flow_monte_carlo_preset').set_value('Tensión')
        app.button_group(key='capital_risk_method').set_value(['Monte Carlo'])
        app.button_group(key='option4_capital_calendar_turbine').set_value(['Ambas turbinas']).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key='capital_cash_risk_preset').value,'Referencia')
        saved=app.session_state['capital_risk_applied_inputs']
        self.assertEqual(saved['Monte Carlo · Flujos del proyecto']['preset'],'Tensión')
        self.assertEqual(saved['Monte Carlo']['preset'],'Referencia')

    def test_direct_calendar_renders_even_when_plan_loader_is_unavailable(self):
        app=AppTest.from_string('''
import streamlit as st
import analysis_option as analysis
import capital_calendar_view as view
import project_flow_view as project
from tests.test_project_flow import fixture_flow
project.load_project_flow=lambda nonce:fixture_flow()
from tests.test_direct_calendar import source
st.session_state['option4_view']='capital'
st.session_state['option4_currency']='CLP'
def direct(nonce):
 st.session_state['direct_nonce']=nonce
 return source()
def unavailable(*args,**kwargs):raise RuntimeError('Plan indisponible en prueba')
view.load_direct_costos=direct
analysis.load_workbook=unavailable
analysis.render_analysis_option(731,lambda *args,**kwargs:None)
''',default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['direct_nonce'],731)
        self.assertTrue(any('Plan indisponible' in item.value for item in app.error))
        component=app.get('component_instance')[0]
        spec=json.loads(re.search(r'<script type="application/json" id="calendar-data">(.*?)</script>',json.loads(component.proto.json_args)['html'],re.S).group(1))
        self.assertTrue(spec['directCosts'])
        self.assertEqual(spec['currency'],'USD')
        self.assertEqual(spec['milestones'],[])


if __name__=='__main__':unittest.main()
