"""The rebuilt calendar reads physical Costos columns, without Plan or cash joins."""
import json
import re
import unittest
from unittest.mock import Mock,patch

import pandas as pd
from streamlit.testing.v1 import AppTest
from capital_calendar_source import parse_costos,select_direct_cash,direct_monthly,load_direct_costos


def raw_source():
    labels=['Columna '+str(i) for i in range(42)]
    for index,name in {0:'ID',1:'Hito objetivo',2:'Capas del Archivo',3:'Sistema',4:'Paquete / línea',5:'Actividad / entregable',35:'Fecha FC / desembolso',38:'Incluir en caja',39:'Validación caja',41:'Caja programada CLP'}.items():labels[index]=name
    items=[('A719','Producto 80 kW','Sí','2.880.000','01-oct-2027'),
        ('A711','Producto 80 kW','Sí','5.120.000','01-oct-2027'),
        ('A612','Producto 80 kW','Sí','200.000','30-oct-2027'),
        ('A613','Producto 80 kW','Sí','200.000','30-oct-2027'),
        ('A614','Producto 80 kW','Sí','250.000','30-oct-2027'),
        ('old','Piloto 80 kW','Sí','1.000.000','15-dic-2025'),
        ('undated','Producto 80 kW','Sí','500.000',''),
        ('small','Piloto 10 kW','Sí','4.000.000','01-nov-2027'),
        ('no','Producto 80 kW','No','9.000.000','01-oct-2027'),
        ('other','Producto 800 kW','Sí','2.000.000','01-oct-2027')]
    rows=[['']*42 for _ in range(4)]+[labels]
    for ident,hito,include,amount,date in items:
        row=['']*42
        for index,value in {0:ident,1:hito,2:'Ingeniería',4:'Paquete de prueba',5:'Actividad '+ident,35:date,38:include,39:'Por validar',41:amount}.items():row[index]=value
        rows.append(row)
    return pd.DataFrame(rows)


def source():
    frame=parse_costos(raw_source())
    frame.attrs.update(source_url='https://example.com/pubhtml',costos_csv='https://example.com/pub?output=csv&gid=42',fetched_at='prueba')
    return frame


class DirectCalendarTests(unittest.TestCase):
    def test_physical_ap_am_b_and_fc_dates_reconcile_before_and_after_fx(self):
        source_frame=source()
        clp=select_direct_cash(source_frame,'80 kW','CLP',980)
        usd=select_direct_cash(source_frame,'80 kW','USD',980)
        self.assertEqual(clp['Caja programada CLP'].sum(),10150000.)
        monthly=direct_monthly(clp).set_index('_month')
        self.assertEqual(monthly.loc[pd.Timestamp('2027-10-01'),'Referencia por validar CLP'],8650000.)
        self.assertEqual(monthly.loc[pd.Timestamp('2025-12-01'),'Referencia por validar CLP'],1000000.)
        self.assertAlmostEqual(direct_monthly(usd)['Referencia por validar CLP'].sum()*980,9650000.)
        self.assertNotIn('other',usd['ID actividad'].tolist())
        self.assertNotIn('no',usd['ID actividad'].tolist())
        self.assertEqual(usd['AP · Caja programada CLP · origen'].sum(),10150000.)
        self.assertEqual(source_frame['AP · Caja programada CLP · origen'].iloc[0],2880000.)

    def test_loader_only_downloads_costos_of_the_provided_publication(self):
        html='items.push({name: "Costos", pageUrl: "sheet", gid: "42"});'
        def get(url,params=None,**kwargs):
            if url.endswith('pubhtml'):return Mock(text=html)
            self.assertEqual(params['gid'],'42')
            return Mock(content=raw_source().to_csv(header=False,index=False).encode('utf-8'))
        with patch('capital_calendar_source.requests.get',side_effect=get) as request:
            frame=load_direct_costos.__wrapped__(123)
        self.assertEqual(request.call_count,2)
        self.assertEqual(len(frame),10)
        self.assertIn('gid=42',frame.attrs['costos_csv'])
        wrong=raw_source();wrong.iloc[4,41]='Saldo pendiente caja CLP'
        with self.assertRaisesRegex(ValueError,'AP'):parse_costos(wrong)
        invalid=raw_source();invalid.iloc[5,41]='importe inválido'
        with self.assertRaisesRegex(ValueError,'AP'):parse_costos(invalid)

    def test_ui_chart_stays_usd_when_dashboard_currency_is_clp(self):
        app=AppTest.from_string('''
import streamlit as st
import capital_calendar_view as view
import project_flow_view as project
from tests.test_project_flow import fixture_flow
project.load_project_flow=lambda nonce:fixture_flow()
from tests.test_direct_calendar import source
st.session_state['option4_currency']='CLP'
st.session_state['option4_fx_rate']=980.
view.load_direct_costos=lambda nonce: source()
view.render_direct_calendar(0)
''',default_timeout=30).run()
        self.assertFalse(app.exception)
        app.button_group(key='project_flow_risk_method').set_value(['Monte Carlo'])
        app.button_group(key='capital_risk_method').set_value(['Monte Carlo'])
        app.button_group(key='option4_capital_calendar_turbine').set_value(['80 kW']).run()
        self.assertFalse(app.exception)
        spec=json.loads(re.search(r'<script type="application/json" id="calendar-data">(.*?)</script>',json.loads(app.get('component_instance')[0].proto.json_args)['html'],re.S).group(1))
        self.assertEqual(spec['currency'],'USD')
        self.assertTrue(spec['directCosts'])
        self.assertEqual(spec['milestones'],[])
        self.assertAlmostEqual(next(month for month in spec['months'] if month['month']=='2027-10')['pending']*980,8650000.)
        self.assertTrue(next(row for row in spec['rows'] if row['id']=='undated')['excluded'])
        proposal=next(item.value for item in app.dataframe if 'Base calendarizada' in item.value.columns)
        self.assertEqual(proposal['Base calendarizada'].sum(),9650000.)


if __name__=='__main__':unittest.main()
