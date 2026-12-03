import io
import json
import re
import unittest
import zipfile
from unittest.mock import Mock,patch
from xml.sax.saxutils import escape
import pandas as pd
from streamlit.testing.v1 import AppTest
from project_flow_source import parse_published_flow,load_project_flow,parse_gantt_components,parse_purchase_details,parse_project_parameters
from project_flow_view import project_simulation_cash


def workbook_fixture(change=0):
    cells={}
    for header in [4,20]:
        cells['A'+str(header)]='Categoría';cells['B'+str(header)]='Total US$'
        if header==4:cells.update(D4=46356.,E4=46363.)
        else:cells.update(C20='nov-26',D20='dic-26')
        for offset,(name,total,a,b) in enumerate([('Gestión',100,50,50),('Ingeniería',200,100,100),('Subtotal actividades',300,150,150),('Contingencia',30,15,15),('Total con contingencia',330,165,165)],1):
            r=str(header+offset);cells['A'+r]=name;cells['B'+r]=total
            first,second=('D','E') if header==4 else ('C','D')
            cells[first+r]=a+(change if header==20 and name=='Gestión' else 0)
            cells[second+r]=b
    xml='<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
    for row in sorted({int(re.search(r'\d+',k)[0]) for k in cells}):
        xml+='<row r="'+str(row)+'">'
        for address,value in cells.items():
            if int(re.search(r'\d+',address)[0])!=row:continue
            if isinstance(value,str):xml+='<c r="'+address+'" t="inlineStr"><is><t>'+escape(value)+'</t></is></c>'
            else:xml+='<c r="'+address+'"><v>'+str(value)+'</v></c>'
        xml+='</row>'
    xml+='</sheetData></worksheet>'
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as book:
        book.writestr('xl/workbook.xml','<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Flujo semanal" r:id="rId1"/></sheets></workbook>')
        book.writestr('xl/_rels/workbook.xml.rels','<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        book.writestr('xl/worksheets/sheet1.xml',xml)
    return out.getvalue()


def fixture_flow():
    d=parse_published_flow(workbook_fixture());d.update(fetched='prueba',url='https://example.com/flujo')
    return d


class ProjectFlowTests(unittest.TestCase):
    def test_parameters_preserve_dates_units_and_published_engineering_values(self):
        sheet={'A4':'Fecha de inicio','C4':46356.,'A5':'Tipo de cambio (CLP por US$)','C5':1000.,
            'A6':'Contingencia sobre el total','C6':.1,'A7':'Semanas por mes','C7':52/12,
            'A8':'Valor HH de ingeniería (CLP por HH)','C8':25000.,'D8':25.,
            'A11':'ac','B11':'Acero','C11':4.8,'D11':7850.,'E11':'Protección publicada','F11':'Proceso publicado',
            'A23':'Gerente de proyecto','C23':5255.1,'D23':5149998.,'E23':'A353',
            'A27':'Palas FRP','A29':'Volumen','C29':.7977222222,'D29':'m³',
            'A41':'Regla de pago de la fuente','A49':'Gestión','D49':'Pendiente'}
        p=parse_project_parameters({'Parámetros':sheet})
        self.assertEqual(p['general'][0]['value'],'2026-11-30')
        self.assertEqual(p['general'][1]['unit'],'CLP/USD')
        self.assertEqual(p['general'][2]['value'],.1)
        self.assertEqual(p['general'][4]['usdPerHH'],25.)
        self.assertEqual(p['materials'][0]['density'],7850.)
        self.assertEqual(p['tariffs'][0]['usdMonth'],5255.1)
        self.assertEqual(p['technical'][0]['rows'][0]['value'],.7977222222)
        self.assertEqual(p['rules'],['Regla de pago de la fuente'])

    def test_purchases_keep_lines_link_gantt_and_reconcile_source_without_subtotals(self):
        gantt=[{'id':'C-01','label':'Actividad de prueba','includedCost':100.}]
        sheet={'A5':'N.º','J5':'Total US$',
            'A6':'D-01','B6':'Generador','C6':'C-01','D6':'P6','E6':'Importado',
            'F6':'Proveedor','G6':2.,'H6':'un','I6':50.,'J6':100.,'K6':13.,
            'B7':'Total despiece de compras','J7':100.}
        rows,issues=parse_purchase_details({'Despiece de compras':sheet},gantt)
        self.assertEqual(len(rows),1)
        self.assertEqual(issues,[])
        self.assertEqual(rows[0]['gantt']['id'],'C-01')
        self.assertEqual(rows[0]['total'],100.)
        self.assertEqual(rows[0]['leadWeeks'],13.)
        sheet['J6']=120.
        _,issues=parse_purchase_details({'Despiece de compras':sheet},gantt)
        self.assertTrue(any('cantidad × precio' in s for s in issues))
        self.assertTrue(any('Total despiece' in s for s in issues))

    def test_gantt_detail_keeps_source_units_excludes_subtotals_and_optional_rows(self):
        gantt={'A5':'ID','C5':'Categoría','R5':'Costo incluido US$',
            'X5':1.,'X4':46356.,'Y5':2.,'Y4':46363.,
            'A7':'G-01','C7':'Gestión','D7':'Gerencia','Q7':1.,'K7':'Mes',
            'G7':1.,'H7':2.,'I7':46356.,'J7':46367.,'M7':300.,'N7':100.,'R7':100.,'X7':50.,'Y7':50.,
            'A8':'I-01','C8':'Ingeniería','D8':'Cálculo','Q8':1.,'K8':'HH','L8':8.,
            'G8':1.,'H8':1.,'I8':46356.,'J8':46360.,'M8':25.,'N8':200.,'R8':200.,'X8':200.,'Y8':0.,
            'A9':'X-01','C9':'Ingeniería','Q9':0.,'K9':'HH','L9':80.,'R9':2000.,
            'D10':'Subtotal','R10':2300.}
        activities,issues=parse_gantt_components({'Gantt':gantt})
        self.assertEqual(issues,[])
        self.assertEqual([a['id'] for a in activities],['G-01','I-01'])
        self.assertIsNone(activities[0]['hh'])
        self.assertIsNone(activities[0]['quantity'])
        self.assertEqual(activities[1]['hh'],8.)
        self.assertEqual(activities[0]['startWeek'],1.)
        self.assertEqual(activities[0]['duration'],2.)
        self.assertEqual(activities[0]['start'],'2026-11-30')
        self.assertEqual(sum(p['amount'] for p in activities[0]['payments']),100.)
        self.assertEqual(activities[0]['payments'][1]['date'],'2026-12-07')
        gantt['Y7']=None
        _,issues=parse_gantt_components({'Gantt':gantt})
        self.assertTrue(any('Y7' in s for s in issues))
        self.assertTrue(any('no concilian' in s for s in issues))

    def test_published_tables_do_not_double_count_totals_and_accumulations(self):
        d=fixture_flow()
        self.assertEqual(d['base'],300)
        self.assertEqual(d['total'],330)
        self.assertEqual(d['weekly'].amount.sum(),330)
        self.assertEqual(d['monthly'].amount.sum(),330)
        self.assertEqual(set(d['totals']),{'Gestión','Ingeniería','Contingencia'})
        self.assertEqual(d['issues'],[])
        self.assertEqual(d['weekly'].date.min(),pd.Timestamp('2026-11-30'))
        self.assertEqual(d['monthly'].date.min(),pd.Timestamp('2026-11-01'))

    def test_monthly_source_is_used_directly_and_discrepancies_are_flagged(self):
        d=parse_published_flow(workbook_fixture(change=10))
        self.assertEqual(d['monthly'].amount.sum(),340)
        self.assertTrue(any('Gestión' in s for s in d['issues']))

    def test_loader_resolves_flujo_semanal_and_reads_unrounded_publication(self):
        with patch('project_flow_source.requests.get',side_effect=[Mock(text='items.push({name: "Flujo semanal", gid: "123"});'),Mock(content=workbook_fixture())]) as get:
            d=load_project_flow.__wrapped__(42)
        self.assertEqual(get.call_count,2)
        self.assertEqual(get.call_args.kwargs['params']['output'],'xlsx')
        self.assertIn('gid=123',d['url'])
        self.assertEqual(d['total'],330)

    def test_html_contains_only_published_flow_and_category_breakdown(self):
        app=AppTest.from_string('''
import project_flow_view as view
from tests.test_project_flow import fixture_flow
view.load_project_flow=lambda nonce:fixture_flow()
view.render_project_flow(0)
''',default_timeout=30).run()
        self.assertFalse(app.exception)
        html=next(json.loads(c.proto.json_args)['html'] for c in app.get('component_instance') if 'id="flow-data"' in json.loads(c.proto.json_args).get('html',''))
        data=json.loads(re.search(r'<script type="application/json" id="flow-data">(.*?)</script>',html,re.S)[1])
        self.assertEqual(data['base'],300)
        self.assertEqual(len(data['weekly']),6)
        self.assertIn('Detalle por categoría',html)
        self.assertEqual(data['simulation']['confidence'],80)
        self.assertEqual(data['simulation']['currency'],'USD')
        self.assertGreater(data['simulation']['proposed'],data['base'])
        self.assertTrue(any('Simulación de inversión' in m.value for m in app.markdown))
        proposal=next(f.value for f in app.dataframe if 'Base calendarizada' in f.value.columns)
        self.assertAlmostEqual(proposal['Base calendarizada'].sum(),300)

    def test_simulation_excludes_contingency_and_converts_usd_once(self):
        d=fixture_flow()
        usd=project_simulation_cash(d,'USD',980)
        clp=project_simulation_cash(d,'CLP',980)
        self.assertEqual(len(usd),4)
        self.assertAlmostEqual(usd['Referencia por validar CLP'].sum(),300)
        self.assertAlmostEqual(clp['Referencia por validar CLP'].sum(),294000)
        self.assertEqual(set(usd['Capas del Archivo']),{'Gestión','Ingeniería'})
        self.assertFalse(usd['_month'].isna().any())
        self.assertEqual(usd['_month'].min(),pd.Timestamp('2026-11-01'))

if __name__=='__main__':unittest.main()
