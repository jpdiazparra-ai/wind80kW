"""Submitted controls drive cash risk results without stale scenario assumptions."""
import unittest
from streamlit.testing.v1 import AppTest


class RiskViewTests(unittest.TestCase):
    def test_controls_recompute_base_and_reject_negative_cash(self):
        app = AppTest.from_string('''
import pandas as pd
import streamlit as st
from capital_risk_view import render_capital_risk
cash=pd.DataFrame({'_month':pd.to_datetime(['2027-01-01','2027-02-01']),
 'Pendiente validado CLP':[100.,200.], 'Referencia por validar CLP':[0.,0.]})
if st.session_state.get('negative'):cash.loc[0,'Pendiente validado CLP']=-100.
render_capital_risk(cash,'10 kW')
''',default_timeout=30).run()
        self.assertFalse(app.exception)
        def proposal():
            return next(item.value for item in app.dataframe if 'Inversión propuesta' in item.value)
        reference = proposal()['Inversión propuesta'].sum()
        app.button_group(key='capital_risk_method').set_value(['Monte Carlo'])
        app.radio(key='capital_cash_risk_preset').set_value('Tensión').run()
        self.assertFalse(app.exception)
        self.assertGreater(proposal()['Inversión propuesta'].sum(),reference)
        app.number_input(key='capital_cash_risk_Tensión_cost').set_value(5.)
        app.button_group(key='capital_risk_method').set_value(['Monte Carlo'])
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertGreater(proposal()['Inversión propuesta'].sum(),reference)
        app.button_group(key='capital_risk_method').set_value(['Pruebas de estrés']).run()
        app.button_group(key='capital_risk_method').set_value(['Monte Carlo']).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key='capital_cash_risk_Tensión_cost').value,5.)
        app.session_state['negative'] = True
        app.button_group(key='capital_risk_method').set_value(['Monte Carlo'])
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any('negativos' in item.value for item in app.info))
        self.assertFalse(any('Inversión propuesta' in item.value for item in app.dataframe))

    def test_four_methods_have_scoped_results_and_general_download(self):
        app=AppTest.from_string("""
import pandas as pd
from capital_risk_view import render_capital_risk
cash=pd.DataFrame({'_month':pd.to_datetime(['2027-01-01','2027-02-01']),
 'Pendiente validado CLP':[100.,200.], 'Referencia por validar CLP':[0.,0.]})
render_capital_risk(cash,'80 kW')
""",default_timeout=30).run()
        from capital_risk_view import METHODS
        self.assertEqual(app.session_state['capital_risk_method'],'Monte Carlo')
        self.assertEqual(len(METHODS),4)
        self.assertNotIn('Hipercubo latino',METHODS)
        for method in METHODS:
            app.button_group(key='capital_risk_method').set_value([method]).run()
            self.assertFalse(app.exception,method)
            self.assertTrue(any(method in item.value for item in app.markdown),method)
            result=next(item.value for item in app.dataframe if 'Base calendarizada' in item.value.columns)
            self.assertAlmostEqual(result['Base calendarizada'].sum(),300.)
            self.assertAlmostEqual(result['Inversión propuesta'].sum(),result['Inversión acumulada'].iloc[-1])
            self.assertEqual(len(app.get('download_button')),3)


if __name__=='__main__':unittest.main()
