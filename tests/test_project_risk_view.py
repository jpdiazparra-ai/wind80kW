import unittest
from streamlit.testing.v1 import AppTest
from capital_risk_view import METHODS


class ProjectRiskViewTests(unittest.TestCase):
    def test_four_project_methods_downloads_and_kpi_stay_scoped(self):
        app=AppTest.from_string('''
import pandas as pd
import streamlit as st
from capital_risk_view import render_capital_risk
from project_risk_view import render_project_simulations

def cash(amount):
 return pd.DataFrame({'_month':pd.to_datetime(['2027-01-01','2027-02-01']),
 'Pendiente validado CLP':[amount,2*amount],'Referencia por validar CLP':[0.,0.]})
render_capital_risk(cash(100.),'Calendario actual')
bundle=render_project_simulations(cash(1000.))
st.session_state['project_kpi']=bundle['monte']['result']['proposed']
st.session_state['all_project_report']=bundle['html']
''',default_timeout=45).run()
        self.assertFalse(app.exception)
        kpi=app.session_state['project_kpi']
        for method in METHODS:
            app.button_group(key='capital_risk_method').set_value(['Monte Carlo'])
            app.button_group(key='project_flow_risk_method').set_value([method]).run()
            self.assertFalse(app.exception,method)
            self.assertAlmostEqual(app.session_state['project_kpi'],kpi)
            monthly=[x.value for x in app.dataframe if 'Base calendarizada' in x.value.columns]
            self.assertTrue(any(abs(t['Base calendarizada'].sum()-3000.)<1e-6 for t in monthly))
            self.assertTrue(any(abs(t['Base calendarizada'].sum()-300.)<1e-6 for t in monthly))
            self.assertEqual(len(app.get('download_button')),6)
            self.assertEqual(app.radio(key='capital_cash_risk_preset').value,'Referencia')
        saved=app.session_state['capital_risk_applied_inputs']
        for method in METHODS:self.assertIn(method+' · Flujos del proyecto',saved)
        self.assertNotIn('Pruebas de estrés',saved)
        report=app.session_state['all_project_report']
        for anchor in ['monte-carlo','estres','tornado','sobol','mapas']:
            self.assertIn('id="'+anchor+'"',report)
        self.assertIn('3.000,00',report)

if __name__=='__main__':unittest.main()
