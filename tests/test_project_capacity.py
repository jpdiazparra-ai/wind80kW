"""30 kW workbook snapshot supplied 2026-12-14; switching never scales the 80 kW budget."""
from io import BytesIO
import json
from pathlib import Path
import re
import unittest
from unittest.mock import Mock,patch
from pptx import Presentation
from streamlit.testing.v1 import AppTest
from project_sources import SOURCE_30,SOURCE_80
from project_flow_source import load_project_flow,parse_published_flow
from project_flow_view import project_simulation_cash
from project_risk_view import risk_scope
from capital_risk_summary import resolved_inputs,run_all
from project_pptx_report import build_project_pptx
from tests.test_project_flow import fixture_flow,workbook_fixture

FIXTURE=Path(__file__).parent/'fixtures/project30_published.xlsx'


def actual30():
    return dict(parse_published_flow(FIXTURE.read_bytes()),capacity_kw=30,source=SOURCE_30,url=SOURCE_30,fetched='14-12-2026')


def export_args(app):
    return next(json.loads(c.proto.json_args) for c in app.get('component_instance') if 'template' in json.loads(c.proto.json_args))


def flow_data(args):
    return json.loads(re.search(r'<script type="application/json" id="flow-data">(.*?)</script>',args['flow'],re.S)[1])


def select_project(app,label):
    # AppTest needs a list for single-select segmented controls on rerun.
    for group in app.button_group:
        if isinstance(group.value,str):group.set_value([group.value])
    app.radio(key='project_investment_capacity').set_value(label).run()


class ProjectCapacityTests(unittest.TestCase):
    def test_published_30kw_structure_and_source_totals_reconcile(self):
        d=actual30()
        self.assertAlmostEqual(d['base'],157688.587)
        self.assertAlmostEqual(d['total'],173457.4457)
        self.assertEqual((len(d['activities']),len(d['purchases'])),(81,24))
        for field in ['issues','detail_issues','purchase_issues']:self.assertEqual(d[field],[])
        self.assertAlmostEqual(project_simulation_cash(d)['Referencia por validar CLP'].sum(),d['base'],delta=.01)

    def test_loader_reads_selected_workbook_and_keeps_source_in_cache_key(self):
        responses=[Mock(text='items.push({name: "Flujo semanal", gid: "123"});'),Mock(content=workbook_fixture()),
                   Mock(text='items.push({name: "Flujo semanal", gid: "456"});'),Mock(content=FIXTURE.read_bytes())]
        load_project_flow.clear()
        try:
            with patch('project_flow_source.requests.get',side_effect=responses) as get:
                first=load_project_flow(987654321,source=SOURCE_80)
                second=load_project_flow(987654321,source=SOURCE_30)
                again=load_project_flow(987654321,source=SOURCE_80)
            self.assertEqual(get.call_count,4)
            self.assertTrue(get.call_args_list[2].args[0].startswith(SOURCE_30.split('?')[0]))
            self.assertIn('gid=456',second['url'])
            self.assertEqual((first['capacity_kw'],second['capacity_kw']),(80,30))
            self.assertEqual(first['base'],again['base'])
            self.assertNotEqual(first['base'],second['base'])
        finally:load_project_flow.clear()

    def test_switching_routes_all_views_and_risk_inputs_to_the_selected_project(self):
        app=AppTest.from_string('''
import project_flow_view as view
from project_sources import SOURCE_30,SOURCE_80
from tests.test_project_capacity import actual30
from tests.test_project_flow import fixture_flow
view.load_project_flow=lambda nonce,source=SOURCE_80: actual30() if source==SOURCE_30 else fixture_flow()
view.render_project_flow(0)
''',default_timeout=45).run()
        self.assertFalse(app.exception)
        initial=export_args(app);self.assertEqual(flow_data(initial)['base'],300.)
        select_project(app,'30 kW')
        self.assertFalse(app.exception)
        args=export_args(app);data=flow_data(args)
        self.assertEqual(data['capacity_kw'],30)
        self.assertAlmostEqual(data['base'],157688.587,delta=.01)
        self.assertEqual(len(data['activities']),81)
        self.assertIn('FLUJOS DEL PROYECTO · 30 kW',args['flow'])
        self.assertIn('30 kW',args['risk'])
        self.assertNotIn('80 kW',args['risk'])
        self.assertIn('MODELO 30KW IMELSA-GRUPOEC 10-12-26.IFC',args['turbine'])
        self.assertIn('id="turbine"',args['template'])
        self.assertNotIn('Turbina V80',args['template'])
        self.assertIn('Proyecto 30 kW',args['template'])
        self.assertIn('D-01',args['purchases'])
        self.assertIn('Gantt técnico',args['gantt'])
        self.assertNotEqual(args['channel'],initial['channel'])
        app.button_group(key='project_flow_risk_method_30kw').set_value(['Monte Carlo'])
        app.selectbox(key='project_flow_30kw_monte_carlo_confidence').set_value(95)
        next(b for b in app.button if b.label=='Actualizar simulación').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(flow_data(export_args(app))['simulation']['confidence'],95)
        app.button_group(key='project_flow_risk_method_30kw').set_value(['Pruebas de estrés']).run()
        self.assertFalse(app.exception)
        select_project(app,'80 kW')
        self.assertFalse(app.exception)
        restored=export_args(app)
        self.assertEqual(flow_data(restored)['base'],300.)
        self.assertEqual(flow_data(restored)['simulation']['confidence'],80)
        self.assertEqual(restored['channel'],initial['channel'])
        select_project(app,'30 kW')
        self.assertFalse(app.exception)
        self.assertEqual(app.button_group(key='project_flow_risk_method_30kw').value,'Pruebas de estrés')
        self.assertEqual(flow_data(export_args(app))['simulation']['confidence'],95)

    def test_both_sums_dates_and_preserves_colliding_activity_and_purchase_ids(self):
        from copy import deepcopy
        from project_combined_flow import combine_project_flows
        first=actual30();first['capacity_kw']=80
        second=actual30();original=deepcopy(second)
        combined=combine_project_flows([first,second])
        self.assertEqual(combined['capacity_kw'],'both')
        self.assertAlmostEqual(combined['base'],first['base']+second['base'])
        self.assertAlmostEqual(combined['weekly'].amount.sum(),first['weekly'].amount.sum()+second['weekly'].amount.sum())
        self.assertEqual(len(combined['activities']),162)
        self.assertEqual(len({a['id'] for a in combined['activities']}),162)
        self.assertEqual(len(combined['purchases']),48)
        self.assertEqual(len({a['id'] for a in combined['purchases']}),48)
        activities={a['id']:a for a in combined['activities']}
        for row in combined['purchases']:
            if row['gantt']:
                self.assertEqual(row['gantt']['id'],row['activity'])
                self.assertEqual(activities[row['activity']]['project'],row['project'])
        self.assertEqual([a['id'] for a in original['activities']],[a['id'] for a in second['activities']])
        for entry in combined['parameters']['general']:
            self.assertTrue(entry['label'].startswith(('80 kW · ','30 kW · ')))

    def test_both_selector_uses_consolidated_flow_and_independent_risk_scope(self):
        app=AppTest.from_string('''
import project_flow_view as view
from project_sources import SOURCE_30,SOURCE_80
from tests.test_project_capacity import actual30
from tests.test_project_flow import fixture_flow
view.load_project_flow=lambda nonce,source=SOURCE_80: actual30() if source==SOURCE_30 else fixture_flow()
view.render_project_flow(0)
''',default_timeout=45).run()
        self.assertFalse(app.exception)
        select_project(app,'Ambos')
        self.assertFalse(app.exception)
        args=export_args(app);data=flow_data(args)
        self.assertEqual(data['capacity_kw'],'both')
        self.assertAlmostEqual(data['base'],157988.587,delta=.01)
        self.assertIn('FLUJOS DEL PROYECTO · 80 + 30 kW',args['flow'])
        self.assertIn('80 + 30 kW',args['risk'])
        self.assertIn('Proyecto 80 + 30 kW',args['template'])
        self.assertEqual(args['capacityKw'],'80_30')
        self.assertIn('MODELO 30KW IMELSA-GRUPOEC 10-12-26.IFC',args['turbine'])
        self.assertEqual(len(data['activities']),81)
        self.assertEqual(data['activities'][0]['project'],'30 kW')
        select_project(app,'80 kW')
        self.assertFalse(app.exception)
        self.assertEqual(flow_data(export_args(app))['base'],300.)
        self.assertNotEqual(risk_scope('both'),risk_scope(80))
        self.assertNotEqual(risk_scope('both'),risk_scope(30))

    def test_combined_powerpoint_is_labelled_as_two_projects(self):
        from project_combined_flow import combine_project_flows
        first=actual30();first['capacity_kw']=80
        data=combine_project_flows([first,actual30()])
        cfg=resolved_inputs({});cfg['Monte Carlo']['samples']=1000;cfg['Sensibilidad Sobol']['samples']=512
        bundle=run_all(project_simulation_cash(data),cfg)
        monte=dict(result=bundle['results']['Monte Carlo'],preset='Referencia')
        deck=Presentation(BytesIO(build_project_pptx(data,{},monte,bundle)))
        text=' '.join(shape.text for slide in deck.slides for shape in slide.shapes if shape.has_text_frame)
        self.assertIn('80 + 30 kW',text)
        self.assertNotIn('both kW',text)
        self.assertGreaterEqual(len(deck.slides),16)
        self.assertAlmostEqual(monte['result']['base'],data['base'],delta=.01)

    def test_30kw_powerpoint_uses_30kw_labels_and_ignores_stale_80kw_geometry(self):
        d=actual30();cfg=resolved_inputs({});cfg['Monte Carlo']['samples']=1000;cfg['Sensibilidad Sobol']['samples']=512
        bundle=run_all(project_simulation_cash(d),cfg);monte=dict(result=bundle['results']['Monte Carlo'],preset='Referencia')
        output=build_project_pptx(d,{'turbine':{'image':'stale V80 image'}},monte,bundle)
        deck=Presentation(BytesIO(output))
        text=' '.join(s.text for slide in deck.slides for s in slide.shapes if s.has_text_frame)
        self.assertGreaterEqual(len(deck.slides),16)
        self.assertIn('30 kW',text)
        self.assertNotIn('80 kW',text)
        self.assertNotIn('V80',text)
        self.assertIn('V30',deck.core_properties.title)
        self.assertNotEqual(risk_scope(80),risk_scope(30))


if __name__=='__main__':unittest.main()
