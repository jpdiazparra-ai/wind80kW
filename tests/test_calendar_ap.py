"""AP is the calendar amount; AM is its sole inclusion condition."""
import unittest
import pandas as pd
from analysis_option import calendar_from_programmed_cash, calendar_turbine_scope
from calendar_html import calendar_payload
from capital_risk import simulate_capital


class CalendarAPTests(unittest.TestCase):
    def test_october_capture_reconciles_to_8650000_without_using_aq_or_balance(self):
        frame=pd.DataFrame({'ID':['A719','A711','A612','A613','A614','excluded'],
            'Caja programada CLP':['2.880.000','5.120.000','200.000','200.000','250.000','99.000.000'],
            'Incluir en caja':['Sí','sí',' SI ','Sí','Sí','No'],
            'Fecha FC / desembolso':['01-oct-2027']*2+['30-oct-2027']*4,
            'Saldo pendiente caja CLP':['100.000.000']*6,
            'Caja por validar CLP':['999.000.000']*6,
            'Estado de pago caja':['No pagado','No pagado','Pagado','Otro','Parcial','No pagado'],
            'Validación caja':['Por validar','Validado','Por validar','Por validar','Por validar','Validado']})
        rows=calendar_from_programmed_cash(frame)
        rows['_month']=rows['_date'].dt.to_period('M').dt.to_timestamp()
        monthly=rows.groupby('_month')[['Pendiente validado CLP','Referencia por validar CLP']].sum(min_count=1).reset_index()
        self.assertEqual(rows['Caja programada CLP'].sum(),8650000.)
        self.assertEqual(monthly[['Pendiente validado CLP','Referencia por validar CLP']].sum().sum(),8650000.)
        self.assertEqual(rows['ID actividad'].tolist(),frame['ID'].iloc[:5].tolist())
        payload=calendar_payload(monthly,cash=rows)
        self.assertEqual(payload['basis'],'AP')
        self.assertEqual(payload['months'][0]['valid'],5120000.)
        self.assertEqual(payload['months'][0]['pending'],3530000.)
        self.assertEqual(simulate_capital(rows,samples=100)['base'],8650000.)

    def test_turbine_uses_costos_hito_instead_of_plan_project(self):
        frame=pd.DataFrame({'ID':['correct80','wrong80','small','large'],
            'Proyecto':['Piloto 10kW','Piloto 80kW','Piloto 10kW','Piloto 80kW'],
            'Hito objetivo':['Plan 10 kW','Plan 80 kW','Plan 10 kW','Plan 80 kW'],
            '_cost_hito_objetivo':['Producto 80 kW','Producto 10 kW','Producto 100 kW','Producto 800 kW'],
            'Incluir en caja':['Sí']*4, 'Caja programada CLP':['307.615.710','155.002.803','999.000','999.000'],
            'Fecha FC / desembolso':['01-oct-2027']*4})
        selected=calendar_turbine_scope(frame,'80 kW')
        self.assertEqual(selected.ID.tolist(),['correct80'])
        self.assertEqual(calendar_from_programmed_cash(selected)['Caja programada CLP'].sum(),307615710.)
        self.assertEqual(calendar_turbine_scope(frame,'10 kW').ID.tolist(),['wrong80'])

    def test_zero_unknown_and_undated_ap_stay_distinct(self):
        frame=pd.DataFrame({'ID':['zero','missing','undated'],
            'Incluir en caja':['Sí']*3,'Caja programada CLP':['0','—','50.000'],
            'Fecha FC / desembolso':['01-oct-2027','01-oct-2027',''],
            'Saldo pendiente caja CLP':['999.000']*3})
        rows=calendar_from_programmed_cash(frame)
        rows['_month']=rows['_date'].dt.to_period('M').dt.to_timestamp()
        monthly=rows.dropna(subset=['_month']).groupby('_month')[['Pendiente validado CLP','Referencia por validar CLP']].sum(min_count=1).reset_index()
        payload=calendar_payload(monthly,cash=rows)
        self.assertFalse(payload['rows'][0]['excluded'])
        self.assertTrue(payload['rows'][1]['excluded'])
        self.assertIsNone(payload['rows'][1]['programmed'])
        self.assertTrue(payload['rows'][2]['excluded'])
        self.assertEqual(payload['rows'][2]['programmed'],50000.)
        self.assertEqual(payload['months'][0]['pending'],0.)


if __name__=='__main__':unittest.main()
