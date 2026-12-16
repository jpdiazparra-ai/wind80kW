import json
import re
import unittest
from streamlit.testing.v1 import AppTest


class CompleteReportTests(unittest.TestCase):
    def test_complete_export_uses_current_monte_carlo_and_shared_snapshot_channel(self):
        app=AppTest.from_string('''
import project_flow_view as view
from tests.test_project_flow import fixture_flow
flow=fixture_flow()
flow['purchases']=[dict(id='D-01',label='Componente',activity='C-01',package='P1',origin='Importado',supplier='Proveedor',quantity=1.,unit='un',price=100.,total=100.,leadWeeks=3.,source='Fuente',notes='',gantt=None)]
flow['purchase_issues']=[]
view.load_project_flow=lambda nonce:flow
view.render_project_flow(0)
''',default_timeout=30).run()
        self.assertFalse(app.exception)
        def export_args():
            return next(json.loads(c.proto.json_args) for c in app.get('component_instance') if 'template' in json.loads(c.proto.json_args))
        args=export_args()
        self.assertIn('Monte Carlo',args['risk'])
        self.assertIn('P80',args['risk'])
        self.assertIn('data-preserve-chart-colors',args['risk'])
        self.assertIn('data-minimal-theme-runtime',args['risk'])
        self.assertIn('data-minimal-theme-runtime',args['template'])
        self.assertIn('Despiece de compras',args['purchases'])
        self.assertIn('Gantt técnico del proyecto',args['gantt'])
        self.assertIn('ENSAMBLE TURBINA 80KW step.STEP',args['turbine'])
        first=json.loads(app.get('component_instance')[0].proto.json_args)['html']
        self.assertIn('id="model-meta"',first)
        flow=json.loads(re.search(r'<script type="application/json" id="flow-data">(.*?)</script>',args['flow'],re.S)[1])
        purchases=json.loads(re.search(r'<script type="application/json" id="purchase-data">(.*?)</script>',args['purchases'],re.S)[1])
        self.assertEqual(flow['reportChannel'],args['channel'])
        self.assertEqual(purchases['reportChannel'],args['channel'])
        self.assertEqual(flow['simulation']['confidence'],80)
        self.assertGreater(flow['simulation']['proposed'],flow['base'])
        self.assertAlmostEqual(sum(row['amount'] for row in flow['weekly']),flow['simulation']['proposed'])
        self.assertAlmostEqual(flow['funding']['rate'],flow['simulation']['proposed']/flow['base']-1)
        for section in ['turbine','investment','gantt','simulation','purchases','parameters']:
            self.assertIn('id="'+section+'"',args['template'])
        app.button_group(key='project_flow_risk_method').set_value(['Monte Carlo'])
        app.selectbox(key='project_flow_monte_carlo_confidence').set_value(90)
        next(b for b in app.button if b.label=='Actualizar simulación').click().run()
        self.assertFalse(app.exception)
        updated=export_args()
        self.assertEqual(updated['channel'],args['channel'])
        self.assertIn('P90',updated['risk'])
        updated_flow=json.loads(re.search(r'<script type="application/json" id="flow-data">(.*?)</script>',updated['flow'],re.S)[1])
        self.assertEqual(updated_flow['simulation']['confidence'],90)
        self.assertGreater(updated_flow['simulation']['proposed'],flow['simulation']['proposed'])
        self.assertGreater(updated_flow['funding']['rate'],flow['funding']['rate'])
        self.assertAlmostEqual(sum(row['amount'] for row in updated_flow['weekly']),updated_flow['simulation']['proposed'])
        self.assertNotEqual(updated['risk'],args['risk'])

if __name__=='__main__':unittest.main()
