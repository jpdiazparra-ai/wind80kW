"""The HTML panels preserve source scope, missing amounts and commercial bases."""
import json
import re
import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest

from analysis_option import capital_comparison_summary, capital_turbine_labels
from capital_explorer import cash_explorer_payload, commercial_explorer_payload, comparison_explorer_payload, build_explorer_html
from commercial_analysis import commercial_breakdown
from tests.test_capital_comparison import sample


class CapitalExplorerTests(unittest.TestCase):
    def test_cash_rows_reconcile_to_turbine_groups_without_repeating_payments(self):
        tasks, cash = sample()
        summary = capital_comparison_summary(tasks, cash, 'Sistema', 'Ambas turbinas')
        categories = tasks['Sistema']+' · '+capital_turbine_labels(tasks)
        result = cash_explorer_payload(summary, 'Sistema', tasks, cash, categories)
        group = next(row for row in result['groups'] if row['id']=='Eléctrico · 10 kW')
        record = next(row for row in result['rows'] if row['id']=='a')
        self.assertEqual(group['total'], 33.)
        self.assertEqual(record['total'], 33.)
        self.assertEqual(record['reference'], 100.)
        self.assertEqual(record['group'], group['id'])
        missing = next(row for row in result['rows'] if row['id']=='c')
        self.assertIsNone(missing['total'])
        self.assertEqual(missing['reference'], 200.)
        self.assertEqual(len(result['rows']), len(tasks))

    def test_commercial_uses_published_amounts_without_multiplying_quantities(self):
        scope = pd.DataFrame({'ID':['A1','A2','A3'],'Sistema':['Mecánico']*3,
            'Comercial anterior':[100.,None,-5.], 'Presupuesto vigente':[120.,90.,-4.],
            'Cantidad':[500.,1.,1.], 'Criterio':['Insumo']*3})
        result = commercial_explorer_payload(commercial_breakdown(scope,'Sistema'),scope,'80 kW','Equipo')
        self.assertEqual(result['groups'][0]['total'], 95.)
        self.assertEqual(result['groups'][0]['second'], 206.)
        self.assertEqual(result['rows'][0]['total'], 100.)
        self.assertIsNone(result['rows'][1]['total'])
        self.assertEqual(result['rows'][2]['total'], -5.)

    def test_hours_comparison_is_not_formatted_as_currency(self):
        frame = pd.DataFrame({'Sistema':['Aspas'], 'HH 10':[0.], 'HH 80':[None],
            'Partidas 10':[1], 'Partidas 80':[2], 'Cobertura % 10':[100.], 'Cobertura % 80':[0.]})
        result = comparison_explorer_payload(frame,'HH','HH informadas')
        self.assertFalse(result['money'])
        self.assertEqual(result['unit'], 'HH')
        self.assertEqual(result['groups'][0]['first'], 0.)
        self.assertIsNone(result['groups'][0]['second'])

    def test_responsible_selector_scopes_details_and_retains_unassigned_people(self):
        app = AppTest.from_string('''
import pandas as pd
from analysis_option import capital_dimension_summary
from capital_charts import render_responsible_funds
tasks=pd.DataFrame({'ID':['a','b'],'Presupuesto referencia':[100.,200.], '_progress':[0.,0.],
    'Entidad responsable':['Empresa','Empresa'],'Responsable persona':['Ana','']})
cash=pd.DataFrame({'ID actividad':['a','b'],'Pendiente validado CLP':[0.,None],
    'Referencia por validar CLP':[10.,20.]})
render_responsible_funds(tasks,cash,capital_dimension_summary)
''').run()
        self.assertFalse(app.exception)
        app.radio[0].set_value('Responsable persona').run()
        self.assertFalse(app.exception)
        html=json.loads(app.get('component_instance')[0].proto.json_args)['html']
        data=json.loads(re.search(r'<script id="explorer-data" type="application/json">(.*?)</script>',html,re.S).group(1))
        self.assertEqual({row['id'] for row in data['groups']}, {'Ana','Sin responsable asignado'})
        self.assertEqual(sum(row['total'] for row in data['groups']),30.)

    def test_labels_cannot_inject_html_into_payload(self):
        tasks,cash=sample()
        payload=cash_explorer_payload(capital_comparison_summary(tasks,cash,'Sistema','Ambas turbinas'),'Sistema')
        payload['title']='</script><img src=x onerror=alert(1)>'
        html=build_explorer_html(payload)
        data=re.search(r'<script id="explorer-data" type="application/json">(.*?)</script>',html,re.S).group(1)
        self.assertNotIn('<img',data)
        self.assertEqual(json.loads(data),payload)


if __name__=='__main__':unittest.main()
