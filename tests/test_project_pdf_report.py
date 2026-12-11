import re
import base64
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
import unittest
from tests.test_project_flow import fixture_flow
from project_flow_view import project_simulation_cash
from project_pdf_report import prepare_report,build_project_pdf
from capital_risk_summary import resolved_inputs,run_all

class TechnicalPdfTests(unittest.TestCase):
    def test_scope_uses_weekly_authority_and_applies_period_focus_and_contingency(self):
        data=fixture_flow();data['monthly']['amount']=999999
        report=prepare_report(data,{'flow':{'mode':'weekly','period':'2026-12-07','focus':'Gestión','include':False,'cumulative':True}})
        self.assertAlmostEqual(report['base'],100.)
        self.assertAlmostEqual(report['monthly'].amount.sum(),report['base'])
        self.assertEqual(list(report['categories'].index),['Gestión'])
        single=prepare_report(data,{'flow':{'mode':'weekly','period':'2026-12-07','focus':'Gestión','include':False}})
        self.assertEqual(single['base'],50.)
    def test_purchases_keep_their_independent_filters_and_original_values(self):
        data=fixture_flow();data['purchases']=[dict(id='D-01',label='Generador',supplier='Proveedor A',package='P1',origin='Importado',total=100.),dict(id='D-02',label='Generador',supplier='Proveedor B',package='P2',origin='Nacional',total=200.)]
        report=prepare_report(data,{'purchases':{'search':'generador','supplier':'Proveedor A','origin':'Importado'}})
        self.assertEqual([r['id'] for r in report['purchases']],['D-01'])
        self.assertEqual(data['purchases'][0]['total'],100.)
    def test_pdf_has_exactly_fifteen_pages_and_applied_plan_reconciles(self):
        data=fixture_flow();configs=resolved_inputs({});configs['Monte Carlo']['samples']=1000;configs['Sensibilidad Sobol']['samples']=512
        bundle=run_all(project_simulation_cash(data),configs);result=bundle['results']['Monte Carlo'];monte={'result':result,'preset':'Referencia'}
        self.assertAlmostEqual(result['monthly']['Inversión propuesta'].sum(),result['proposed'])
        pdf=build_project_pdf(data,{'flow':{'mode':'weekly'}},monte,bundle)
        self.assertTrue(pdf.startswith(b'%PDF-'))
        self.assertIn(b'Ventorq Technologies',pdf)
        self.assertEqual(len(re.findall(rb'/Type\s*/Page\b',pdf)),15)
        with self.assertRaisesRegex(ValueError,'Moneda'):
            build_project_pdf(data,{},monte,bundle,'CLP',0)

    def test_report_gantt_filters_are_independent_of_cash_filters(self):
        from project_gantt_view import gantt_activities
        data={'activities':[dict(id='G-01',label='Gestión',category='Gestión',owner='A',start='2026-11-30',end='2027-12-31',duration=57),dict(id='I-01',label='Ingeniería',category='Ingeniería',owner='B',start='2027-01-01',end='2027-01-30',duration=4)]}
        filtered=gantt_activities(data,{'category':'Gestión'})
        self.assertEqual([r['id'] for r in filtered],['G-01'])
        self.assertEqual(filtered[0]['end'],'2027-12-31')

    def test_component_request_generates_a_download_response_without_a_rerun_loop(self):
        source="""
import project_complete_report as view
from tests.test_project_flow import fixture_flow
from project_flow_view import project_simulation_cash
from capital_risk_summary import resolved_inputs,run_all
flow=fixture_flow();cash=project_simulation_cash(flow);cfg=resolved_inputs({})
cfg['Monte Carlo']['samples']=1000;cfg['Sensibilidad Sobol']['samples']=512
bundle=run_all(cash,cfg)
context=dict(data=flow,cash=cash,configs=cfg,monte={'result':bundle['results']['Monte Carlo'],'preset':'Referencia'},currency='USD',fx=980.)
view.render_complete_download('flow','risk',None,'test-channel',pdf_context=context)
"""
        event={'type':'pptx-request','requestId':'technical-request','states':{'flow':{'mode':'weekly'}}}
        with patch('project_complete_report.complete_report_component',return_value=lambda **kwargs:event):
            app=AppTest.from_string(source,default_timeout=30).run()
        self.assertFalse(app.exception)
        response=app.session_state['project_pptx_export_response']
        self.assertEqual(response['requestId'],'technical-request')
        self.assertNotIn('error',response)
        document=base64.b64decode(response['data'])
        self.assertTrue(document.startswith(b'PK'))
        self.assertTrue(response['filename'].endswith('.pptx'))
        self.assertTrue(response['filename'].startswith('Vertical_Axis_Wind_Turbine_'))

if __name__=='__main__':unittest.main()
