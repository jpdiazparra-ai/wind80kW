"""Plan activities without Costos remain technical work, not invented cash."""
import unittest
from unittest.mock import Mock, patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from analysis_option import load_workbook


LOAD = load_workbook.__wrapped__


def source_frames():
    def table(columns, records):
        return pd.DataFrame([['']*len(columns) for _ in range(4)]+[columns]+
            [[row.get(field, '') for field in columns] for row in records])
    plan_fields = ['ID','Proyecto','Hito objetivo','Sistema','Paquete / línea',
        'Actividad / entregable','Avance físico','Inicio base','Fin base','Fin previsto actual','Fin real',
        'Presupuesto referencia','Presupuesto vigente','Comercial anterior','Costo para producto',
        'Responsable persona']
    plan = []
    for identifier in ('A1','A664','A665'):
        plan.append(dict(ID=identifier, Proyecto='Piloto 80kW', **{'Hito objetivo':'Producto 80 kW',
            'Sistema':'Mecánica y transmisión', 'Paquete / línea':'Tren de potencia',
            'Actividad / entregable':'Trabajo '+identifier, 'Avance físico':'0,0%',
            'Inicio base':'30-jun-27','Fin base':'30-jun-27','Fin previsto actual':'30-jun-27',
            'Presupuesto referencia':'99.999','Presupuesto vigente':'99.999',
            'Comercial anterior':'99.999','Costo para producto':'Aplica'}))
    cost_fields = ['ID','Hito objetivo','Presupuesto referencia','Presupuesto vigente',
        'Comercial anterior','Costo para producto','Registros conciliados','AC económico',
        'EAC económico','VAC al cierre','EV','PV','CPI','SPI','ETC actualizado',
        'Fecha FC / desembolso','Saldo pendiente caja CLP','Estado de pago caja','Incluir en caja',
        'Validación caja','Caja programada CLP','Caja por validar CLP','Sustento / observaciones',
        'Alerta caja','Caja sin fecha CLP']
    costs = [dict(ID='A1', **{'Hito objetivo':'Producto 80 kW','Presupuesto referencia':'1.000',
        'Presupuesto vigente':'1.000','Comercial anterior':'800','Costo para producto':'Aplica',
        'Fecha FC / desembolso':'30-nov-26','Saldo pendiente caja CLP':'1.000',
        'Estado de pago caja':'No pagado','Incluir en caja':'Sí','Validación caja':'Validado',
        'Caja programada CLP':'1.000','Caja por validar CLP':'—'})]
    return dict(Plan=table(plan_fields,plan), Costos=table(cost_fields,costs),
        Revision=table(['ID','Estado / avance actual','Control de dependencia'],[{'ID':'A1'}]),
        Resumen=pd.DataFrame([['',''],['',''],['',''],['','25-nov-2026']]))


def load_frames(frames):
    def response(url, params, **kwargs):
        return Mock(content=frames[params['gid']].to_csv(index=False,header=False).encode('utf-8'))
    with patch('analysis_option.requests.get',side_effect=response), patch('analysis_option.time.sleep'):
        return LOAD(0, source_url='https://example.com/source',
            sheets=tuple((name,name) for name in frames))


class WorkbookCostGapTests(unittest.TestCase):
    def test_new_plan_activities_survive_with_unknown_costs_and_no_cash(self):
        tasks,cash,_,_=load_frames(source_frames())
        self.assertEqual(set(tasks.ID), {'A1','A664','A665'})
        self.assertEqual(tasks.attrs['missing_cost_ids'], ['A664','A665'])
        pending=tasks[tasks['_cost_record_missing']]
        self.assertEqual(pending.ID.tolist(), ['A664','A665'])
        self.assertTrue(pending['Inicio base'].notna().all())
        for field in ['Presupuesto referencia','Presupuesto vigente','Comercial anterior']:
            self.assertTrue(pending[field].isna().all(), field)
        self.assertTrue(pending['_source_costs_row'].isna().all())
        self.assertTrue(pending['Costo para producto'].isna().all())
        self.assertEqual(tasks['Presupuesto vigente'].sum(min_count=1), 1000.)
        self.assertEqual(cash['ID actividad'].tolist(), ['A1'])
        self.assertEqual(cash['Saldo pendiente CLP'].sum(min_count=1),1000.)

    def test_orphan_cost_and_duplicate_records_still_block_financial_omissions(self):
        frames=source_frames()
        frames['Plan']=frames['Plan'].iloc[:5]
        with self.assertRaisesRegex(ValueError,'Faltan en Plan: A1'):
            load_frames(frames)
        frames=source_frames()
        frames['Costos']=pd.concat([frames['Costos'],frames['Costos'].iloc[5:6]],ignore_index=True)
        with self.assertRaisesRegex(ValueError,'Costos contiene IDs duplicados'):
            load_frames(frames)

    def test_linked_ids_remove_pending_status(self):
        frames=source_frames()
        frames['Costos']=pd.concat([frames['Costos'],frames['Costos'].iloc[5:6].copy(),
            frames['Costos'].iloc[5:6].copy()],ignore_index=True)
        frames['Costos'].iloc[6,0]='A664'
        frames['Costos'].iloc[7,0]='A665'
        tasks,_,_,_=load_frames(frames)
        self.assertEqual(tasks.attrs['missing_cost_ids'], [])
        self.assertFalse(tasks['_cost_record_missing'].any())

    def test_calendar_fields_are_owned_by_costos_when_plan_repeats_headers(self):
        frames=source_frames()
        for field,value in [('Caja programada CLP','999.000.000'),('Incluir en caja','No'),('Fecha FC / desembolso','01-ene-2030')]:
            column=frames['Plan'].shape[1]
            frames['Plan'][column]=''
            frames['Plan'].iloc[4,column]=field
            frames['Plan'].iloc[5:,column]=value
        tasks,_,_,_=load_frames(frames)
        row=tasks.set_index('ID').loc['A1']
        self.assertEqual(row['Caja programada CLP'],'1.000')
        self.assertEqual(row['Incluir en caja'],'Sí')
        self.assertEqual(row['Fecha FC / desembolso'],'30-nov-26')
        self.assertEqual(row['_cost_calendar_ap_clp'],1000.)

    def test_user_sees_pending_ids_and_can_continue(self):
        app=AppTest.from_string('''
from analysis_option import render_cost_reconciliation_notice
import pandas as pd
tasks=pd.DataFrame({'ID':['A664','A665'], '_cost_record_missing':[True,True]})
render_cost_reconciliation_notice(tasks)
''', default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertIn('A664, A665', app.warning[0].value)
        self.assertIn('sin informar', app.warning[0].value)
        self.assertEqual(app.dataframe[0].value.ID.tolist(), ['A664','A665'])


if __name__ == '__main__':
    unittest.main()
