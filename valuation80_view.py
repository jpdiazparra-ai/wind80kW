"""Executive report for the standalone 80 kW case, sharing the established palette."""
import html
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from valuation_html_export import export_dataframe, export_plotly_chart

from display_currency import currency_code, exchange_rate
from projection_matrix import render_projection_matrix
from valuation_data import column_name
from valuation80_data import SOURCE, SHEETS, load_valuation80
from valuation_finance import complete_sum, divide, projection_diagnostics
from valuation_interactive import diagnostics_panel, diagnostics_definitions, dcf_lab
from valuation_lcoe import lcoe_text
from valuation80_lcoe import summary_lcoe80
from valuation80_unit import unit_cost_inputs80, commercial_unit80, sale_prices80
from market_study import render_market_study
from valuation_costs import load_cost_report
from valuation_view import (BLUE_UNIT_PALETTE, NAVY, TEAL, GOLD, ORANGE, kpis, context, section, plot, money, pct, count,
    displayed, financial_table, annual_bars, investment_details, operating, cash_view, chart_theme)

COMMERCIAL_PALETTE80 = ['#003366', '#00509E', '#007ACC', '#66A3FF', '#CCE0FF', '#00509E', '#66A3FF']
PREFIX = 'option4_valuation80'
MAIN_TABS = ['Evaluación 80 kW','Datos y supuestos','Inversión y socios','Resultados y caja',
    'Ventas y fabricación','Costo turbina','Gastos operativos','Activos y desarrollo','Controles y fuentes','Estudio de mercado']


def summary_factor80():
    migration=PREFIX+'_lcoe_default35'
    key=PREFIX+'_summary_lcoe_factor'
    if not st.session_state.get(migration,False):
        if st.session_state.get(key)==30:st.session_state[key]=35
        st.session_state[migration]=True
    return st.session_state.get(key,35)/100


def summary_lcoe_panel80(model, equipment_cost=None):
    summary_factor80()
    with st.container(key=PREFIX+'_summary_lcoe'):
        st.html('<style>.st-key-'+PREFIX+'_summary_lcoe .valuation-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}'
            '.st-key-'+PREFIX+'_summary_lcoe .valuation-kpis article{padding:10px 12px;}'
            '.st-key-'+PREFIX+'_summary_lcoe .valuation-kpis strong{font-size:21px;}</style>')
        st.markdown('##### LCOE · energía de la turbina de 80 kW')
        factor=st.slider('Factor de planta neto (%)',min_value=1,max_value=100,value=35,step=1,
            key=PREFIX+'_summary_lcoe_factor',help='Único supuesto editable de este panel. Incluye disponibilidad y pérdidas; no se descuentan nuevamente.')/100
        try:result=summary_lcoe80(model,factor,exchange_rate(),equipment_cost=equipment_cost)
        except ValueError as exc:
            st.info('LCOE sin cálculo: '+str(exc));return
        kpis([('LCOE · '+currency_code()+'/kWh',lcoe_text(result['lcoe']),lcoe_text(result['lcoe'],True)+' / MWh'),
            ('Generación neta anual',f'{result["energy_y1"]/1000:,.1f}'.replace(',','X').replace('.',',').replace('X','.')+' MWh','80 kW × 8.760 h × '+pct(factor))])
        factors=sorted(set([v/100 for v in range(5,101,5)]+[factor]))
        curve=[summary_lcoe80(model,v,exchange_rate(),equipment_cost=equipment_cost)['lcoe'] for v in factors]
        fig=go.Figure(go.Scatter(x=[v*100 for v in factors],y=[displayed(v) for v in curve],mode='lines',
            line=dict(color=TEAL,width=2.5),showlegend=False,customdata=[lcoe_text(v) for v in curve],
            hovertemplate='FP %{x:.0f}%<br>%{customdata} / kWh<extra></extra>'))
        fig.add_trace(go.Scatter(x=[factor*100],y=[displayed(result['lcoe'])],mode='markers',marker=dict(color=NAVY,size=9),
            showlegend=False,customdata=[lcoe_text(result['lcoe'])],hovertemplate='Escenario activo · FP %{x:.0f}%<br>%{customdata} / kWh<extra></extra>'))
        fig.add_vline(x=factor*100,line_dash='dot',line_color=GOLD)
        fig.update_xaxes(title_text='Factor de planta neto (%)',range=[0,102])
        fig.update_yaxes(title_text=currency_code()+'/kWh',rangemode='tozero')
        plot(fig,'80_summary_lcoe_factor',210,palette=BLUE_UNIT_PALETTE)
        st.caption(('CAPEX ref.: '+money(result['capex'])+' · O&M supuesto: '+money(result['fixed_om'])+'/año · Vida: 20 años · Tasa real: 8 %.').replace('$',r'\$'))
        with st.expander('Bases y alcance del LCOE'):
            st.caption('CAPEX sin IVA: '+result['price_source']+'. Se usa el precio de venta sin IVA mostrado: equipamiento del alcance seleccionado + OPEX por turbina. O&M anual: hipótesis fija del 2 % de ese precio; no es el OPEX de la empresa fabricante. Vida útil y tasa son supuestos ilustrativos, independientes del DCF.')
            st.caption('LCOE = valor presente de CAPEX y O&M / valor presente de la energía neta. Generación anual = 80 × 8.760 × FP. Moneda constante, sin degradación, impuestos, reposiciones ni valor residual. Costos adicionales de sitio no incluidos en el precio quedan pendientes de completar; el resultado es indicativo.')
        return result


def unit_cost_overview80(model, mode='Total'):
    from commercial_analysis import commercial_composition_scope, commercial_selection_totals, commercial_scope_label
    data=unit_cost_inputs80(model)
    subtotal=float('nan');coverage='Fuente de costos no disponible'
    try:
        costs=load_cost_report(model['fetched_at'])
        if mode == 'Total':
            totals=costs['totals']
        else:
            scope=commercial_composition_scope(costs['scope'], mode)
            totals=commercial_selection_totals(scope)
            totals.update(Informadas=int(scope['Comercial anterior'].notna().sum()), Partidas=len(scope))
        subtotal=totals['Comercial anterior']/exchange_rate()
        coverage=str(totals['Informadas'])+'/'+str(totals['Partidas'])+' partidas con monto · subtotal informado'
    except Exception:
        st.caption('No se pudo consultar el costo informado del Producto 80 kW; los valores de la hoja 07 siguen disponibles.')
    prices=sale_prices80(model,exchange_rate(),equipment_cost=subtotal)
    rows=[('Costo equipamiento turbina',subtotal,commercial_scope_label(mode)+' · '+coverage,'cost'),
        ('OPEX por turbina',data['opex'],data['references'].get('opex','Sin referencia')+' · OPEX unitario publicado','cost')]
    rows.extend([('Precio de venta · sin IVA',prices['net'],
        'Costo equipamiento turbina + OPEX por turbina','net'),
        ('Precio de venta · con IVA',prices['gross'],'IVA referencial '+pct(prices['vat_rate']),'gross')])
    cells=''.join('<tr class="'+kind+'"><th scope="row">'+html.escape(label)+'<small>'+html.escape(note)+'</small></th>'
        '<td>'+html.escape(money(value))+'</td><td>'+html.escape(money(value/80))+' <small>/ kW</small></td></tr>'
        for label,value,note,kind in rows)
    st.html('<section class="unit-economics-card"><header><div><h4>Costos y precio · 80 kW</h4>'
        '<p>Una misma vista por equipo y por potencia</p></div><span>Margen proveedor <b>'+html.escape(pct(data['margin']))+'</b></span></header>'
        '<div class="unit-economics-scroll"><table><thead><tr><th scope="col">Concepto</th><th scope="col">Por equipo · '+currency_code()+'</th>'
        '<th scope="col">Por kW · '+currency_code()+'</th></tr></thead><tbody>'+cells+'</tbody></table></div></section>')
    labels=['Costo equipamiento turbina','OPEX por turbina','Precio de venta · sin IVA']
    values=[subtotal,data['opex'],prices['net']]
    fig=go.Figure(go.Bar(x=[displayed(v) for v in values],y=labels,orientation='h',
        marker_color=[GOLD,NAVY,TEAL],text=[money(v) for v in values],textposition='outside',cliponaxis=False,
        customdata=[money(v) for v in values],hovertemplate='%{y}<br>%{customdata} / equipo<extra></extra>'))
    fig.update_layout(title='Evolución del costo unitario del equipo',showlegend=False)
    fig.update_yaxes(autorange='reversed')
    maximum=max([displayed(v) for v in values if pd.notna(v)]+[1])
    fig.update_xaxes(title_text=currency_code()+' / equipo',range=[0,maximum*1.3])
    plot(fig,'80_evaluation_unit',280,palette=BLUE_UNIT_PALETTE)
    with st.expander('Fuentes y criterios de costos y precios'):
        st.caption('Costo informado: Estrategia de Capital y Costos, Producto 80 kW, partidas Aplica, Comercial anterior. Alcance seleccionado: '+commercial_scope_label(mode)+'. Solo equipo turbina excluye fundaciones y anclajes, montaje y logística. Los faltantes no se estiman; el subtotal no acredita un costo final completo ni se suma a la hoja 07.')
        st.caption('OPEX por turbina: '+data['references'].get('opex','Sin referencia')+'. Precio sin IVA = costo de equipamiento del alcance seleccionado + OPEX por turbina. La suma no aplica un margen adicional.')
        st.caption('Precio con IVA = precio sin IVA × (1 + tasa de IVA referencial de 03 Supuestos). Por kW: cada importe por equipo / 80. El LCOE usa el mismo precio sin IVA. Si faltan montos de equipamiento, el precio usa el subtotal informado y conserva su cobertura visible.')
    return subtotal



def unit_products(model, year):
    row = model['annual'].loc[lambda f:f['Año'].eq(year)].iloc[0]
    units, sales, cost = row['units_80'], row['sales_80'], row['cost_80']
    gross = sales-cost if pd.notna(cost) and pd.notna(row['cogs']) and abs(cost-row['cogs'])<=5 else float('nan')
    variable = row['opex_80']
    return pd.DataFrame([{'Turbina': '80 kW', 'Potencia kW': 80, 'Entregas': units,
        'Precio / equipo': divide(sales, units), 'Fabricación / equipo': divide(cost, units),
        'Margen bruto / equipo': divide(gross, units), 'OPEX específico / equipo': divide(variable, units),
        'Contribución / equipo': divide(gross-variable, units), 'Margen bruto %': divide(gross, sales)}])


def unit_panel80(model):
    section('02 / ECONOMÍA UNITARIA', 'Turbina de 80 kW · margen y escala')
    options = model['annual'].loc[lambda f:f['Año modelo'].gt(0), 'Año'].tolist()
    key = PREFIX+'_unit_year'
    if key in st.session_state and st.session_state[key] not in options:st.session_state[key]=options[0]
    left, right = st.columns(2)
    with left:year = st.selectbox('Año de economía unitaria', options, key=key)
    with right:basis = st.radio('Base de comparación', ['Por equipo', 'Por kW'], horizontal=True, key=PREFIX+'_basis')
    products = unit_products(model, year)
    unit = products.iloc[0]
    kpis([('Precio por equipo', money(unit['Precio / equipo']), year),
        ('Fabricación por equipo', money(unit['Fabricación / equipo']), 'Costo total / entregas, incluidos terceros'),
        ('Margen bruto', pct(unit['Margen bruto %']), money(unit['Margen bruto / equipo'])+' por equipo'),
        ('Contribución por equipo', money(unit['Contribución / equipo']), 'Después de entrega/flota; antes de estructura')])
    divisor = 80 if basis=='Por kW' else 1
    fig = go.Figure()
    for field, label, color in [('Fabricación / equipo','Fabricación',NAVY), ('OPEX específico / equipo','Entrega y flota',GOLD), ('Contribución / equipo','Contribución',TEAL)]:
        fig.add_trace(go.Bar(y=['80 kW'], x=[displayed(unit[field])/divisor], name=label, orientation='h', marker_color=color,
            customdata=[money(unit[field]/divisor)], hovertemplate='%{customdata}<extra>%{fullData.name}</extra>'))
    if pd.notna(unit['Precio / equipo']):fig.add_vline(x=displayed(unit['Precio / equipo'])/divisor,line_dash='dash',line_color=ORANGE,annotation_text='Precio de venta')
    fig.update_layout(barmode='relative', title='Composición del precio · '+basis.lower())
    fig.update_xaxes(title_text=currency_code()+(' / kW' if divisor==80 else ' / equipo'))
    plot(fig,'80_unit_composition',280)
    financial_table(products.drop(columns='Potencia kW'), ['Precio / equipo','Fabricación / equipo','Margen bruto / equipo','OPEX específico / equipo','Contribución / equipo'], ['Margen bruto %'])
    context('Costos y contribución', 'Entrega y flota procede de 08 Gastos operativos. La estructura operativa permanece separada; la contribución por equipo no equivale al EBITDA por equipo. El costo de fabricación conserva el alcance y los presupuestos pendientes de la fuente.')
    with st.expander('Costo base por componente · referencia de fabricación'):
        if model['components'].empty:
            st.info('La hoja 07 no publica un detalle de componentes con la estructura esperada. Los resultados financieros y el PDF conservan sus fuentes propias.')
        else:
            financial_table(model['components'], ['USD base / equipo'])
            st.caption('Detalle publicado en USD/equipo de 07, con los nombres actuales de componentes o sistemas. Los saldos por desglosar se conservan como referencia y no se suman automáticamente. No equivale al costo con margen del proveedor ni al precio de venta.')


RESULTS_THEME80 = {
    'palette': {**BLUE_UNIT_PALETTE, NAVY:'#003366', TEAL:'#007ACC', GOLD:'#66A3FF', ORANGE:'#00509E'},
    'series': {'Ventas':'#003366', 'EBITDA':'#007ACC', 'Flujo libre':'#66A3FF',
        'Flujo libre anual':'#66A3FF', 'Caja libre al cierre':'#00509E',
        'Entregas 80 kW':'#00509E', 'Turbina de 80 kW':'#00509E', 'Capacidad propia':'#007ACC',
        'Flujo neto antes de capital':'#66A3FF', 'Aporte propuesto':'#007ACC',
        'Cobros recibidos':'#00509E', 'Ingresos por entregas':'#003366',
        'Anticipos pendientes al cierre':'#66A3FF'},
    'kpis': {'ventas':'#003366', 'ebitda':'#007ACC', 'flujo':'#66A3FF', 'caja':'#00509E'},
    'waterfall': {'increasing':dict(marker_color='#003366'),
        'decreasing':dict(marker_color='#CCE0FF'), 'totals':dict(marker_color='#007ACC')},
}


OPEX_THEME80 = {
    'palette': RESULTS_THEME80['palette'],
    'series': {'Estructura':'#00509E', 'Entrega y flota':'#007ACC'},
    'kpis': {'opex total':'#003366', 'estructura':'#00509E', 'entrega':'#007ACC', 'cobertura':'#66A3FF'},
}
ASSETS_THEME80 = {
    'palette': {**BLUE_UNIT_PALETTE, NAVY:'#003366', GOLD:'#00509E', TEAL:'#007ACC', ORANGE:'#66A3FF'},
    'series': {'Valor contable':'#003366', 'Depreciación':'#66A3FF'},
    'kpis': {'activos':'#003366', 'desarrollo':'#00509E', 'stock':'#007ACC', 'repuestos':'#66A3FF'},
}


@contextmanager
def blue_financial_panel80(name, theme):
    with st.container(key=PREFIX+'_'+name):
        css=Path(__file__).with_name('assets').joinpath('results80.css').read_text()
        st.html('<style>'+css+'</style>')
        token=chart_theme.set(theme)
        try:
            yield
        finally:
            chart_theme.reset(token)


def results80(model, year):
    with blue_financial_panel80('results', RESULTS_THEME80):
        st.caption('04 Resultados y flujo · 05 Balance y cobros · 06 Caja mensual')
        st.html('<div class="results-color-key" aria-label="Colores de los indicadores">'
            '<span class="sales">Ventas</span><span class="ebitda">EBITDA</span>'
            '<span class="flow">Flujo libre</span><span class="cash">Caja al cierre</span></div>')
        projection80(model)
        operating(model,year)
        cash_view(model,year,key_prefix=PREFIX)


def projection80(model):
    section('02 / PROYECCIÓN','Operación y caja del negocio de 80 kW')
    operating = model['annual'].loc[lambda f:f['Año modelo'].gt(0)]
    options = operating['Año'].tolist()
    key = PREFIX+'_range'
    if key in st.session_state and any(v not in options for v in st.session_state[key]):del st.session_state[key]
    first,last = st.select_slider('Período del resumen', options, value=(options[0],options[4]), key=key)
    frame = operating.loc[lambda f:f['Año'].between(first,last)]
    d = projection_diagnostics(frame)
    kpis([('Ventas acumuladas',money(d['sales']),first+'–'+last),('Margen EBITDA ponderado',pct(d['margin']),'Σ EBITDA / Σ ventas'),
        ('Flujo libre acumulado',money(d['fcff']),'Σ flujo operativo del período'),('Caja libre al cierre',money(d['cash_close']),'Saldo del último año seleccionado')])
    metric=st.radio('Vista de la proyección',['Ventas y EBITDA','Flujo libre y caja','Entregas y capacidad'],horizontal=True,key=PREFIX+'_projection_metric')
    if metric=='Ventas y EBITDA':annual_bars(frame,[('sales','Ventas',NAVY),('ebitda','EBITDA',TEAL)],'80_projection_income',metric)
    else:
        fig=go.Figure()
        if metric=='Flujo libre y caja':
            fig.add_trace(go.Bar(x=frame['Año'],y=displayed(frame['fcff'])/1e6,name='Flujo libre anual',marker_color=TEAL))
            fig.add_trace(go.Scatter(x=frame['Año'],y=displayed(frame['cash_free'])/1e6,name='Caja libre al cierre',line=dict(color=NAVY,width=3)))
            fig.update_yaxes(title_text='MM '+currency_code())
        else:
            fig.add_trace(go.Bar(x=frame['Año'],y=frame['units_80'],name='Entregas 80 kW',marker_color=NAVY))
            fig.add_trace(go.Scatter(x=frame['Año'],y=frame['capacity'],name='Capacidad propia',line=dict(color=TEAL,dash='dash')))
            fig.update_yaxes(title_text='Equipos por año')
        fig.update_xaxes(type='category');fig.update_layout(title=metric);plot(fig,'80_projection_other')
    context('Ratios del período',f'CAGR de ventas: {pct(d["cagr"])} · Conversión flujo libre/EBITDA: {pct(d["cash_conversion"])} · Entregas externas: {pct(d["external_share"])}. El flujo incluye anticipos, IVA, inventario y CAPEX; los saldos de caja no se suman.')
    fields=[('Demanda 80 kW','demand_80','n'),('Entregas 80 kW','units_80','n'),('Capacidad propia','capacity','n'),('Fabricación externa','external','n'),('Demanda sin atender','unserved','n'),('Ventas','sales','m'),('Fabricación','cogs','m'),('OPEX','opex','m'),('EBITDA','ebitda','m'),('Margen EBITDA','ebitda_margin','p'),('Flujo libre','fcff','m'),('CAPEX','capex','m'),('Anticipos al cierre','advances','m'),('Caja libre al cierre','cash_free','m')]
    render_projection_matrix(frame,fields,key=PREFIX+'_annual_matrix',
        title='Proyección anual · 80 kW',theme='blue')


def evaluation_table(frame):
    """Format the published executive indicators without rebuilding rounded values."""
    result=frame.copy()
    result['Valor publicado']=[money(r['Valor']) if r['Unidad'].startswith('USD') else pct(r['Valor']) if r['Unidad']=='%' else count(r['Valor']) for _,r in frame.iterrows()]
    result['Unidad']=result['Unidad'].str.replace('USD',currency_code(),regex=False)
    export_dataframe(result[['Concepto','Valor publicado','Unidad','Fuente']],hide_index=True,use_container_width=True,
        column_config={'Concepto':st.column_config.TextColumn(width='large'),'Fuente':st.column_config.TextColumn(width='large')})


def overview80(model, refresh_nonce=0, *, include_cost=True):
    s,a,e=model['scalars'],model['annual'],model['evaluation']
    section('00 / EVALUACIÓN','El caso de 80 kW en una mirada')
    st.caption('Resultados y valorización · arranque e inversión · primeros cinco años. La economía unitaria y sus respaldos se consultan en Costo turbina. Cifras publicadas en 00 Evaluación.' if not include_cost else 'Resultados y valorización · arranque e inversión · economía unitaria y respaldos · primeros cinco años. Cifras publicadas en 00 Evaluación.')
    from valuation80_report import report80_payload
    try:
        pdf=report80_payload(model,currency_code(),exchange_rate(),layout_version=11,
            capacity_factor=summary_factor80())
        st.download_button('Descargar PDF ejecutivo · 80 kW',pdf,
            file_name='Turbina_80kW_Caso_exclusivo_'+currency_code()+'.pdf',mime='application/pdf',key=PREFIX+'_pdf',on_click='ignore',
            help='Siete páginas: evaluación, inversión, proyección, economía unitaria, desembolsos, gastos operativos y LCOE con el factor de planta seleccionado.')
    except Exception as exc:
        st.button('PDF ejecutivo no disponible',disabled=True,key=PREFIX+'_pdf_unavailable')
        st.caption('No se pudo preparar el PDF completo con costos y desembolsos del subbloque 1: '+str(exc))
    with st.container(border=True):
        section('01 / RESULTADOS Y VALORIZACIÓN','Desempeño del primer año y valor del proyecto')
        first_year=e['projection'].iloc[0]['Año']
        kpis([('Ventas netas · año 1',money(s['sales_y1']),first_year+' · ingresos por entregas'),
            ('EBITDA · año 1',money(s['ebitda_y1']),'Margen publicado '+pct(s['ebitda_margin_y1'])),
            ('Flujo libre operativo · año 1',money(s['fcff_y1']),'Incluye capital de trabajo, anticipos, IVA y CAPEX'),
            ('Anticipos pendientes · año 1',money(s['advances_y1']),'Obligación por equipos pendientes de entrega')])
        left,right=st.columns(2,gap='large')
        with left:
            r=a.loc[lambda f:f['Año modelo'].eq(1)].iloc[0]
            vals=[s['sales_y1'],-r['cogs'],-r['opex'],s['ebitda_y1']]
            fig=go.Figure(go.Waterfall(x=['Ventas netas','Fabricación','OPEX','EBITDA'],y=[displayed(v)/1e6 for v in vals],
                measure=['relative','relative','relative','total'],text=[money(v,True) for v in vals],textposition='outside',
                increasing=dict(marker_color=TEAL),decreasing=dict(marker_color=GOLD),totals=dict(marker_color=NAVY)))
            fig.update_layout(title='De las ventas al EBITDA · '+first_year,showlegend=False)
            fig.update_yaxes(title_text='MM '+currency_code(),range=[0,displayed(s['sales_y1'])/1e6*1.2]);plot(fig,'80_evaluation_ebitda',350)
            st.caption('Componentes de fabricación y OPEX: 04 Resultados y flujo. Ventas y EBITDA: 00 Evaluación; pueden existir diferencias de redondeo.')
        with right:
            values=[s['npv_cash'],s['npv_economic'],s['dcf']]
            fig=go.Figure(go.Bar(y=['VAN operativo sin terminal','VAN económico sin terminal','DCF previo al aporte'],
                x=[displayed(v)/1e6 for v in values],orientation='h',marker_color=[GOLD,TEAL,NAVY],
                text=[money(v,True) for v in values],textposition='outside',cliponaxis=False))
            fig.update_layout(title='Tres lecturas del valor del proyecto',showlegend=False)
            fig.update_xaxes(title_text='MM '+currency_code(),range=[min(0,min(displayed(v)/1e6 for v in values)*1.2),max(displayed(v)/1e6 for v in values)*1.35])
            fig.update_yaxes(autorange='reversed');plot(fig,'80_evaluation_values',350)
        kpis([('DCF patrimonial previo al aporte',money(s['dcf']),'Fecha base '+str(s['valuation_date'])),
            ('TIR económica sin terminal',pct(s['irr_economic']),'Incorpora el valor de los activos aportados'),
            ('Recuperación de caja descontada',count(e['recovery_years'])+(' año' if e['recovery_years']==1 else ' años'),'Año completo publicado · flujo de caja de FW'),
            ('Peso del terminal',pct(s['terminal_weight']),'Tasa '+pct(s['rate'])+' · crecimiento '+pct(s['growth']))],secondary=True)
        context('Calidad del flujo y alcance del valor',f'El aumento de anticipos representa {pct(e["contribution_ratio"])} del flujo libre del primer año. Los anticipos financian pedidos pendientes y no equivalen a utilidad. El VAN económico resta el valor de activos aportados; el DCF incluye el terminal mediante {e["terminal_method"]}. La TIR económica corresponde al proyecto; el payback publicado es recuperación de caja, no recuperación económica interpolada ni retorno del socio.')
        with st.expander('Cifras exactas y referencias · resultados y valorización'):evaluation_table(e['results'])
    with st.container(border=True):
        section('02 / ARRANQUE E INVERSIÓN','Del aporte propuesto a la caja disponible')
        f=e['funding'].set_index('Concepto')['Valor']
        kpis([('Capital primario propuesto',money(f['Capital primario']),'Estado '+model['status']+' · aporte '+e['funding_date']),
            ('Pago secundario',money(f['Pago secundario']),'Pago a accionistas fuera de FW'),
            ('Participación final inversionista',pct(f['Participación final del inversionista']),'Precio previo '+money(f['Valor previo implícito negociado'])),
            ('Caja libre al cierre · año 0',money(f['Caja libre al cierre · año 0']),'Después del financiamiento del caso')])
        left,right=st.columns(2,gap='large')
        with left:
            values=[f['Capital primario'],-f['Consumo neto de caja · año 0'],f['Puente teórico máximo requerido'],f['Caja libre al cierre · año 0']]
            fig=go.Figure(go.Waterfall(x=['Aporte primario','Consumo de arranque','Puente teórico','Caja libre'],
                y=[displayed(v)/1e6 for v in values],measure=['relative','relative','relative','total'],
                text=[money(v,True) for v in values],textposition='outside',increasing=dict(marker_color=TEAL),
                decreasing=dict(marker_color=GOLD),totals=dict(marker_color=NAVY)))
            fig.update_layout(title='Aplicación de fondos en el año 0',showlegend=False)
            span=max(abs(displayed(v)/1e6) for v in values) or 1
            fig.update_yaxes(title_text='MM '+currency_code(),range=[min(0,displayed(values[-1])/1e6)-span*.14,span*1.18]);plot(fig,'80_evaluation_funding',350)
        with right:
            values=[f['Caja libre al cierre · año 0'],f['Brecha para caja objetivo · año 0']]
            fig=go.Figure()
            for value,label,color in zip(values,['Caja libre disponible','Brecha para caja objetivo'],[TEAL,ORANGE]):
                fig.add_trace(go.Bar(y=['Caja objetivo al cierre'],x=[displayed(value)/1e6],name=label,orientation='h',marker_color=color,
                    customdata=[money(value)],hovertemplate='%{customdata}<extra>%{fullData.name}</extra>'))
            target=displayed(f['Caja objetivo al cierre · año 0'])/1e6
            fig.add_vline(x=target,line_color=NAVY,line_dash='dash',annotation_text='Objetivo '+money(f['Caja objetivo al cierre · año 0'],True))
            fig.update_layout(title='Cobertura de la reserva objetivo',barmode='relative');fig.update_xaxes(title_text='MM '+currency_code(),range=[0,max(target,sum(displayed(v)/1e6 for v in values),.001)*1.25]);plot(fig,'80_evaluation_reserve',350)
        kpis([('Consumo neto de arranque',money(f['Consumo neto de caja · año 0']),'Uso de caja · año 0'),
            ('Caja objetivo',money(f['Caja objetivo al cierre · año 0']),'Referencia de liquidez al cierre'),
            ('Brecha para caja objetivo',money(f['Brecha para caja objetivo · año 0']),'Necesidad residual para conservar la reserva'),
            ('Puente teórico requerido',money(f['Puente teórico máximo requerido']),'Financiamiento por conseguir, según calendario')],secondary=True)
        context('Precio y disponibilidad del capital',f'Valor previo implícito: {money(f["Valor previo implícito negociado"])} · valor posterior: {money(f["Valor posterior implícito negociado"])}. El precio usa el mismo valor por acción en los tramos primario y secundario. El aporte está en estado {model["status"]}; la caja publicada lo proyecta. El DCF supone que los activos aportados estarán disponibles para operar.')
        with st.expander('Cifras exactas y referencias · inversión y financiamiento'):evaluation_table(e['funding'])
    if include_cost:
        turbine_cost80(model, refresh_nonce)
    with st.container(border=True):
        section('03 / PRIMEROS CINCO AÑOS','Trayectoria comercial, rentabilidad y caja')
        p=e['projection'];sales=complete_sum(p['sales']);ebitda=complete_sum(p['ebitda'])
        kpis([('Ventas acumuladas',money(sales),p.iloc[0]['Año']+'–'+p.iloc[-1]['Año']),
            ('Margen EBITDA ponderado',pct(divide(ebitda,sales)),'Σ EBITDA / Σ ventas · derivado'),
            ('Flujo libre acumulado',money(complete_sum(p['fcff'])),'Suma de los cinco flujos anuales'),
            ('Caja libre al último cierre',money(p.iloc[-1]['cash_free']),'Saldo final · no suma de saldos')])
        left,right=st.columns(2,gap='large')
        with left:annual_bars(p,[('sales','Ventas netas',NAVY),('ebitda','EBITDA',TEAL)],'80_evaluation_five_income','Ventas y EBITDA · cinco años')
        with right:
            fig=go.Figure(go.Bar(x=p['Año'],y=displayed(p['fcff'])/1e6,name='Flujo libre anual',marker_color=TEAL))
            fig.add_trace(go.Scatter(x=p['Año'],y=displayed(p['cash_free'])/1e6,name='Caja libre al cierre',mode='lines+markers',line=dict(color=NAVY,width=3)))
            fig.update_layout(title='Generación de flujo y saldo disponible');fig.update_yaxes(title_text='MM '+currency_code());fig.update_xaxes(type='category');plot(fig,'80_evaluation_five_cash')
        left,right=st.columns(2,gap='large')
        with left:
            fig=go.Figure()
            for field,label,color in [('demand_80','Demanda',GOLD),('units_80','Entregas',NAVY),('external','Fabricación externa',ORANGE),('unserved','Demanda sin atender',TEAL)]:
                fig.add_trace(go.Bar(x=p['Año'],y=p[field],name=label,marker_color=color))
            fig.add_trace(go.Scatter(x=p['Año'],y=p['capacity'],name='Capacidad propia',line=dict(color=TEAL,dash='dash'),mode='lines+markers'))
            fig.update_layout(title='Demanda, entregas y capacidad',barmode='group');fig.update_yaxes(title_text='Equipos / año');fig.update_xaxes(type='category');plot(fig,'80_evaluation_five_capacity')
        with right:annual_bars(p,[('advances','Anticipos al cierre',GOLD),('capex','CAPEX pagado por FW',NAVY)],'80_evaluation_five_commitments','Anticipos pendientes y reinversión')
        metrics=[('Demanda proyectada','demand_80','n'),('Capacidad propia','capacity','n'),('Entregas','units_80','n'),('Fabricación externa','external','n'),('Demanda sin atender','unserved','n'),('Ventas netas','sales','m'),('EBITDA','ebitda','m'),('Margen EBITDA','ebitda_margin','p'),('Flujo libre operativo','fcff','m'),('CAPEX pagado por FW','capex','m'),('Anticipos pendientes','advances','m'),('Caja libre al cierre','cash_free','m')]
        render_projection_matrix(p,metrics,key=PREFIX+'_five_year_matrix',
            title='Primeros cinco años · 80 kW',theme='blue')
        st.caption('Los cinco años y los valores proceden directamente de 00 Evaluación. Los acumulados y el margen ponderado son derivados; caja y anticipos son saldos de cierre. El detalle anual completo y el calendario mensual se consultan en Resultados y caja.')


def turbine_cost80(model, refresh_nonce=0):
    """Unit economics, LCOE and commercial-cost evidence for the 80 kW turbine."""
    with st.container(border=True,key=PREFIX+'_unit_economics'):
        st.html('<style>'+Path(__file__).with_name('assets').joinpath('commercial80.css').read_text()+'</style>')
        section('01 / ECONOMÍA UNITARIA Y RESPALDOS','Lo que deja cada turbina entregada')
        from commercial_analysis import render_commercial_scope
        mode=render_commercial_scope('Turbina de 80 kW', default_mode='Comercial')
        st.caption('El alcance actualiza el equipamiento, el precio de venta y el LCOE. El OPEX por turbina procede de la hoja 07; la proyección financiera conserva los valores publicados.')
        u=commercial_unit80(model,exchange_rate())
        left,right=st.columns(2,gap='large')
        with left:
            equipment_cost=unit_cost_overview80(model, mode)
        with right:
            base_lcoe=summary_lcoe_panel80(model, equipment_cost)
        st.caption('Entregas del primer año: '+count(u['Equipos entregados'])+' equipos. Los precios y el LCOE respetan la moneda de origen; CLP usa el TC del panel izquierdo; los flujos y el DCF conservan la proyección publicada.')
        if base_lcoe is not None:
            from commercial_analysis import commercial_scope_label
            from monte_carlo_view import render_lcoe_monte_carlo
            render_lcoe_monte_carlo(base_lcoe, capacity_factor=summary_factor80(),
                scope=commercial_scope_label(mode), source_revision=model['fetched_at'])
        with st.container(key=PREFIX+'_commercial_detail'):
            from analysis_option import load_workbook, number
            from commercial_analysis import render_commercial_analysis
            from display_currency import convert_workbook
            try:
                tasks, cash, _, _ = load_workbook(refresh_nonce)
            except Exception as exc:
                st.error('No se pudo cargar la fuente de costos: '+str(exc))
            else:
                tasks, _ = convert_workbook(tasks, cash, number)
                render_commercial_analysis(tasks, fixed_project='Turbina de 80 kW', embedded=True,
                    scope_selector_suffix='detail80', palette=COMMERCIAL_PALETTE80,
                    title='Costo comercial de la turbina de 80 kW',
                    table_colors={'summary_bg':'#CCE0FF', 'summary_text':'#003366',
                        'detail_bg':'#E4EFFF', 'detail_text':'#00509E'})


def inputs80(model):
    section('00 + 03 / DATOS Y SUPUESTOS','Las variables que construyen el caso')
    st.caption('Datos publicados de escenario, capacidad, cobros, precios e inversión. Los cambios del caso se realizan en la hoja de origen.')
    s=model['scalars']
    kpis([('Escenario',model['scenario'],'Producción '+model['production']),('Anticipo de clientes',pct(s['advance_rate']),count(s['advance_days'])+' días antes de entregar'),
        ('Tasa de descuento',pct(s['rate']),'Crecimiento terminal '+pct(s['growth'])),('Primer año de operación',str(int(s['first_year'])),'Fecha base DCF '+str(s['valuation_date']))])
    dcf_lab(model,key_prefix=PREFIX)
    st.markdown('##### Sensibilidad publicada · precio y tasa')
    sens=model['sensitivity'].pivot(index='Tasa',columns='Precio x',values='DCF USD').sort_index()
    fig=go.Figure(go.Heatmap(z=displayed(sens.to_numpy())/1e6,x=sens.columns,y=sens.index,
        text=[[money(v,True) for v in r] for r in sens.to_numpy()],texttemplate='%{text}',
        colorscale=[[0,'#EDF3F6'],[.5,'#7DBBB3'],[1,NAVY]],xgap=5,ygap=5,colorbar=dict(title='MM '+currency_code())))
    fig.update_xaxes(title_text='Multiplicador de precio',tickvals=sens.columns);fig.update_yaxes(title_text='Tasa de descuento',tickformat='.0%',tickvals=sens.index,autorange='reversed');plot(fig,'80_sensitivity')
    from valuation_data import Sheet, number
    inputs=Sheet('00 Datos de entrada',model['raw']['00 Datos de entrada'])
    groups={};group=None
    for i,row in enumerate(inputs.rows,1):
        label=inputs.cell(f'B{i}')
        if label[:2] in ['01','02','03'] and '   ' in label:
            group=label[5:].strip();groups[group]=[];continue
        if label.startswith('04   '):break
        value=inputs.cell(f'C{i}')
        if group and label and value and label!='Variable':
            direct=inputs.cell(f'D{i}')
            has_unit=bool(direct) and pd.isna(number(direct))
            unit=direct if has_unit else inputs.cell(f'E{i}')
            note=inputs.cell(f'E{i}') if has_unit else inputs.cell(f'F{i}')
            groups[group].append({'Variable':label,'Valor publicado':value,'Unidad':unit if len(unit)<25 else '',
                'Criterio':note,'Fuente':f'00 Datos de entrada!C{i}'})
    for title,rows in groups.items():
        st.markdown('##### '+title.capitalize())
        export_dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True,column_config={'Variable':st.column_config.TextColumn(width='large'),'Criterio':st.column_config.TextColumn(width='large')})
    st.caption('Esta tabla conserva monedas y unidades originales, incluida la moneda publicada del precio inicial; no representa valores convertidos por el selector de visualización.')
    with st.expander('Calendario manual de demanda, capacidad e inversión'):
        header=next(i for i in range(1,len(inputs.rows)+1) if inputs.cell(f'C{i}')==str(int(s['first_year'])))
        years=inputs.rows[header-1][2:12]
        rows=[{'Variable':inputs.cell(f'B{i}'),**{year:inputs.cell(f'{column_name(j+3)}{i}') or 'Sin ajuste manual' for j,year in enumerate(years)}} for i in range(header+1,header+5) if inputs.cell(f'B{i}')]
        export_dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
        st.caption('Una celda vacía usa la proyección o conserva capacidad; un cero explícito conserva su efecto en el caso publicado.')
    with st.expander('Indicadores derivados y definiciones de rentabilidad'):
        diagnostics_panel(model)
        diagnostics_definitions()
    with st.expander('Supuestos técnicos y financieros de 03 · detalle publicado'):
        raw=model['raw']['03 Supuestos'];rows=[]
        for i,r in enumerate(raw,1):
            if len(r)>7 and r[2] and r[4] and r[7] and r[2] not in ['Supuesto','Variable']:
                rows.append({'Supuesto':r[2],'Valor publicado':r[4],'Unidad':r[5],'Criterio':r[7],'Fuente':f'03 Supuestos!E{i}'})
        export_dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True,height=400)


def opex80(model,year):
    with blue_financial_panel80('opex', OPEX_THEME80):
        st.html('<div class="results-color-key" aria-label="Colores de gastos operativos">'
            '<span style="--series-color:#00509E">Estructura</span>'
            '<span style="--series-color:#007ACC">Entrega y flota</span></div>')
        _opex80(model,year)


def _opex80(model,year):
    section('08 / GASTOS OPERATIVOS','Estructura, entregas y flota · '+year)
    opex=model['opex'].loc[lambda f:f['Año'].eq(year)].copy()
    row=model['annual'].loc[lambda f:f['Año'].eq(year)].iloc[0]
    kpis([('OPEX total',money(row['opex']),year),('Estructura operativa',money(row['opex_common']),'Dotación, administración y operación de planta'),
        ('Entrega y flota',money(row['opex_80']),'Costos asociados a equipos y conectividad'),('Cobertura del detalle',str(opex['USD'].notna().sum())+' / '+str(len(opex)),'Partidas y ajustes con importe publicado')])
    left,right=st.columns(2,gap='large')
    with left:
        agg=opex.groupby('Área')['USD'].agg(complete_sum).sort_values()
        fig=go.Figure(go.Bar(y=agg.index,x=displayed(agg)/1e6,orientation='h',marker_color=NAVY,customdata=[money(v) for v in agg],hovertemplate='%{y}<br>%{customdata}<extra></extra>'))
        fig.update_layout(title='Distribución de gastos por área');fig.update_xaxes(title_text='MM '+currency_code());plot(fig,'80_opex_area',440)
    with right:annual_bars(model['annual'].loc[lambda f:f['Año modelo'].gt(0)],[('opex_common','Estructura',NAVY),('opex_80','Entrega y flota',TEAL)],'80_opex_trend','Evolución del presupuesto operativo')
    statuses=sorted(opex['Estado'].dropna().unique());key=PREFIX+'_opex_status'
    if key in st.session_state:st.session_state[key]=[v for v in st.session_state[key] if v in statuses]
    selected=st.multiselect('Estado del presupuesto OPEX',statuses,key=key,placeholder='Todos los estados publicados')
    if selected:opex=opex[opex['Estado'].isin(selected)]
    financial_table(opex[['ID','Área','Concepto','Destino','USD','Estado','Fuente']].rename(columns={'USD':'Presupuesto'}),['Presupuesto'])
    st.caption('08 Gastos operativos: detalle CLP convertido con el tipo de cambio interno del modelo, más ajustes USD una sola vez. Los filtros afectan el detalle; los KPI y gráficos conservan el presupuesto completo del año.')


def assets80(model):
    with blue_financial_panel80('assets', ASSETS_THEME80):
        st.html('<div class="results-color-key" aria-label="Colores de activos y desarrollo">'
            '<span style="--series-color:#003366">Activos aportados</span>'
            '<span style="--series-color:#00509E">Desarrollo y preoperacionales</span>'
            '<span style="--series-color:#007ACC">Stock de producción</span>'
            '<span style="--series-color:#66A3FF">Repuestos</span></div>')
        _assets80(model)


def _assets80(model):
    section('09 / ACTIVOS Y DESARROLLO','Recursos de arranque e industrialización')
    s=model['scalars'];assets=model['assets'].copy()
    kpis([('Activos aportados en especie',money(s['assets_in_kind']),'Aporte patrimonial sin entrada de efectivo'),('Desarrollo y preoperacionales',money(s['preop']),'Incluye el presupuesto de hitos'),
        ('Stock inicial de producción',money(s['production_stock']),'Incluido en capital de trabajo'),('Repuestos de planta',money(s['plant_spares']),'Reserva inicial con reposición OPEX')])
    left,right=st.columns(2,gap='large')
    with left:
        values=[s['assets_in_kind'],s['preop'],s['production_stock'],s['plant_spares']]
        fig=go.Figure(go.Pie(labels=['Activos en especie','Preoperacionales','Stock de producción','Repuestos de planta'],values=values,hole=.64,
            marker=dict(colors=[NAVY,GOLD,TEAL,ORANGE]),customdata=[money(v) for v in values],textinfo='percent',hovertemplate='%{label}<br>%{customdata}<extra></extra>'))
        fig.update_layout(title='Composición de la inversión económica inicial');plot(fig,'80_assets_investment',390)
    with right:annual_bars(model['annual'],[('assets_book','Valor contable',NAVY),('asset_da','Depreciación',GOLD)],'80_assets_book','Activos y depreciación · diez años')
    include=st.checkbox('Incluir referencias históricas de capital de trabajo',key=PREFIX+'_include_wc')
    if not include:assets=assets.loc[lambda f:~f['Naturaleza'].eq('Capital de trabajo')]
    financial_table(assets,['Costo aplicado USD'])
    st.caption('Registro CAP e INV de 09, columna P: costo aplicado. CT histórico es referencia y no se suma de nuevo. Los activos en especie no consumen caja de FW.')
    section('09 / DESARROLLO INDUSTRIAL','Presupuesto por hito y responsable')
    agg=model['development'].groupby('Fase',sort=False)['USD base'].agg(complete_sum)
    fig=go.Figure(go.Bar(y=agg.index,x=displayed(agg)/1e6,orientation='h',marker_color=NAVY,text=[money(v,True) for v in agg],textposition='outside',cliponaxis=False))
    fig.update_layout(title='Distribución del desarrollo · presupuesto base');fig.update_xaxes(title_text='MM '+currency_code(),range=[0,displayed(agg).max()/1e6*1.4]);plot(fig,'80_development')
    financial_table(model['development'],['USD base'])
    context('Alcance del desarrollo','Distribución base provisional de 09 Activos y arranque. Los hitos ya están incluidos en CAP-001 y CAP-002; no se suman nuevamente al gasto preoperacional aplicado. Permisos, puesta en marcha y ajustes se conservan en el registro de origen.')


def audit80(model):
    section('01 / TRAZABILIDAD','Conciliaciones y condiciones del caso de 80 kW')
    checks=model['checks'];native=model['native_checks']
    kpis([('Controles propios conciliados',f'{checks["Estado"].eq("Conciliado").sum()} / {len(checks)}','Contraste entre CSV y cálculos independientes'),
        ('Controles de la fuente',str(len(native)),'Incluye lógica, presupuestos y financiamiento'),
        ('Condiciones por resolver',str(len(model['pending'])),'Estados publicados; no se dan por validados'),
        ('Tipo de cambio del modelo',count(model['scalars']['model_fx'])+' CLP/USD','Diferente del tipo de cambio de presentación')])
    export_dataframe(checks,hide_index=True,use_container_width=True)
    st.caption('Las diferencias y tolerancias conservan su unidad de control. El CSV redondea valores; los controles publicados usan precisión interna. Una conciliación no valida un contrato ni un presupuesto.')
    st.markdown('##### Controles publicados · hoja 10')
    export_dataframe(native,hide_index=True,use_container_width=True,height=420)
    st.markdown('##### Localización de indicadores')
    export_dataframe(model['provenance'],hide_index=True,use_container_width=True,height=350)
    st.markdown('##### Revisión íntegra de las once pestañas de origen')
    sheet=st.selectbox('Pestaña de la fuente',list(SHEETS),key=PREFIX+'_source_sheet')
    rows=model['raw'][sheet];width=max(map(len,rows))
    frame=pd.DataFrame([r+['']*(width-len(r)) for r in rows],columns=[column_name(i+1) for i in range(width)])
    frame.insert(0,'Fila',range(1,len(frame)+1))
    export_dataframe(frame,hide_index=True,use_container_width=True,height=430)
    st.link_button('Abrir pestaña en la fuente · 80 kW',SOURCE+'html#gid='+SHEETS[sheet])
    st.download_button('Descargar pestaña original · CSV',frame.to_csv(index=False).encode('utf-8-sig'),file_name=sheet.replace(' ','_')+'_80kW.csv',mime='text/csv',key=PREFIX+'_raw_csv',on_click='ignore')
    if not model['formula_errors'].empty:export_dataframe(model['formula_errors'],hide_index=True,use_container_width=True)


def render_valuation80(refresh_nonce=0, *, show_header=True):
    from valuation_html_export import export_scope, render_tab_download
    from uuid import uuid4
    export_id=uuid4().hex
    with export_scope(), st.container(key=PREFIX):
        css=Path(__file__).with_name('assets').joinpath('valuation.css').read_text().replace('.st-key-option4_valuation', '.st-key-'+PREFIX)
        st.html('<style>'+css+'</style>')
        try:
            with st.spinner('Leyendo el modelo exclusivo de 80 kW y sus once pestañas…'):model=load_valuation80(refresh_nonce)
        except Exception as exc:
            st.error(f'No se pudo cargar la fuente de 80 kW: {exc}')
            st.link_button('Abrir modelo de 80 kW',SOURCE+'html')
            return
        s=model['scalars']
        # This export belongs only to BLOQUE 2 · SUB BLOQUE 2 and uses its current model.
        # Keep it beside the shared floating refresh control in every tab.
        st.html('''<style>
        .st-key-option4_valuation80_pptx{position:fixed!important;
          right:calc(max(18px,env(safe-area-inset-right)) + 128px);
          bottom:max(18px,env(safe-area-inset-bottom));z-index:1000000;
          width:auto!important;height:auto!important;}
        .st-key-option4_valuation80_pptx button{min-height:40px;padding:10px 15px;
          background:#262A2D;color:#FBFAF7;border:1px solid #936747;border-radius:9px;}
        .st-key-option4_valuation80_pptx button p{font-size:12px;font-weight:600;}
        .st-key-option4_valuation80_pptx button:hover,
        .st-key-option4_valuation80_pptx button:focus{
          background:#343A3E!important;color:#FBFAF7!important;border-color:#936747!important;}
        .st-key-option4_valuation80_pptx button:focus-visible{outline:2px solid #936747;outline-offset:3px;}
        @media print{.st-key-option4_valuation80_pptx{display:none!important;}}
        </style>''')
        try:
            from valuation80_pptx import valuation80_pptx_payload
            presentation=valuation80_pptx_payload(model,currency_code(),exchange_rate())
            st.download_button('PPT · 10 láminas',presentation,
                file_name='Vertical_Axis_Wind_Turbine_Caso_80kW_'+currency_code()+'.pptx',
                mime='application/vnd.openxmlformats-officedocument.presentationml.presentation',
                key=PREFIX+'_pptx',icon=':material/download:',on_click='ignore',
                help='Portada, índice, evaluación, inversión y socios, resultados, caja, fabricación, activos, desarrollo y controles. Datos actuales del BLOQUE 2 · SUB BLOQUE 2.')
        except Exception as exc:
            st.warning('No se pudo preparar el PowerPoint del BLOQUE 2 · SUB BLOQUE 2: '+str(exc))
        title = '<h2>Caso de Inversión · 80 kW</h2>' if show_header else ''
        st.html('<header class="valuation-hero"><div><span>BLOQUE 2 · SUB BLOQUE 2 · TURBINA DE 80 kW</span>'+title+'<p>Modelo exclusivo: valorización, fabricación, desarrollo industrial, operación y caja.</p></div><div class="valuation-badges"><b>'+html.escape(model['scenario'])+'</b><b>Producción '+html.escape(model['production'])+'</b><b>Aporte: '+html.escape(model['status'])+'</b></div></header>')
        with st.expander('Fuente, moneda y año de detalle'):
            st.caption(f'Fecha base DCF: {s["valuation_date"]} · Consulta: {model["fetched_at"]} · Hora de Santiago · Proyección {int(s["first_year"])}–{int(s["first_year"])+9}')
            st.caption(f'Fuente en USD nominales · Visualización {currency_code()} · TC de presentación {exchange_rate():,.2f} CLP/USD · TC interno del modelo {s["model_fx"]:,.2f} CLP/USD. La conversión se aplica una sola vez.')
            st.caption('Consulta independiente de once pestañas, incluida 10 Controles. Recarga mediante Actualizar todo y al usar los controles; las simulaciones no modifican la fuente.')
            st.link_button('Abrir documento exclusivo de 80 kW',SOURCE+'html')
            options=model['annual'].loc[lambda f:f['Año modelo'].gt(0),'Año'].tolist()
            key=PREFIX+'_year'
            if key in st.session_state and st.session_state[key] not in options:st.session_state[key]=options[0]
            year=st.selectbox('Año operativo para los detalles',options,key=key)
        issues=model['checks'].loc[lambda f:~f['Estado'].eq('Conciliado')]
        if not issues.empty:st.warning(f'{len(issues)} conciliaciones requieren revisión; consulta Controles y fuentes.')
        if not model['formula_errors'].empty:st.error('La fuente contiene errores de fórmula; revisa su ubicación en trazabilidad.')
        render_tab_download(model,MAIN_TABS,currency_code(),exchange_rate(),year,export_id)
        tabs=st.tabs(MAIN_TABS)
        with tabs[0]:overview80(model, refresh_nonce, include_cost=False)
        with tabs[1]:inputs80(model)
        with tabs[2]:investment_details(model)
        with tabs[3]:results80(model,year)
        with tabs[4]:
            st.caption('07 Ventas y producción · economía por equipo y componentes de fabricación')
            unit_panel80(model)
        with tabs[5]:turbine_cost80(model, refresh_nonce)
        with tabs[6]:opex80(model,year)
        with tabs[7]:assets80(model)
        with tabs[8]:audit80(model)

        with tabs[9]:render_market_study(refresh_nonce)
        st.html('<span hidden data-valuation-export-complete="'+export_id+'"></span>')
