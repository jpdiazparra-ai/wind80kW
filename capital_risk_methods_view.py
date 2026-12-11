"""Shared presentation and exports for stress, tornado and Sobol funding analyses."""
import html
import json
from dataclasses import asdict

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from capital_risk_methods import (FACTORS, STRESS_CASES, TORNADO_RANGES,
    stress_cases, tornado_analysis, simulate_sobol)
from capital_risk_view import _chart, _figures, _method, risk_controls, NAVY, TEAL, GOLD
from display_currency import amount, currency_code
from capital_risk_state import applied_inputs, save_inputs
from risk_assumptions_html import assumptions_html
from html_download import html_download_button

SLUGS = {'Pruebas de estrés':'estres', 'Sensibilidad tornado':'tornado', 'Sensibilidad Sobol':'sobol'}


@st.cache_data(show_spinner=False, max_entries=8)
def _sobol(cash, settings, samples, confidence):
    return simulate_sobol(cash,settings,samples,confidence)


def _money(value):
    if pd.isna(value):
        return 'Sin informar'
    text=f'{value:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('US$ ' if currency_code() == 'USD' else '$ ') + text


def _percent(value):
    return 'Sin variación' if pd.isna(value) else f'{value*100:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')+' %'


def _monthly_chart(monthly):
    fig=go.Figure()
    for field,color in [('Base calendarizada','#cfdae1'),('Inversión propuesta',TEAL)]:
        fig.add_bar(x=monthly['Mes'],y=monthly[field],name=field,marker_color=color,hovertemplate='%{y:,.2f}<extra>%{fullData.name}</extra>')
    for field,color in [('Inversión con mínimo',GOLD),('Inversión con máximo',NAVY)]:
        if field in monthly:
            fig.add_scatter(x=monthly['Mes'],y=monthly[field],name=field,line=dict(color=color,width=2,dash='dot'),hovertemplate='%{y:,.2f}<extra>%{fullData.name}</extra>')
    fig.update_layout(barmode='group',bargap=.28)
    fig.update_xaxes(tickformat='%b %Y')
    return _chart(fig,'Plan de inversión por mes · '+currency_code())


def _table_html(frame, indices=False):
    formatters={field:(_percent if indices else _money)
        for field in frame.select_dtypes(include='number').columns}
    return frame.to_html(index=False,formatters=formatters,na_rep='Sin variación' if indices else 'Sin informar',border=0)


def _report(method,turbine,result,cards,monthly,detail,figures,notes,assumptions,indices=False):
    charts=''
    for index,original in enumerate(figures):
        fig=go.Figure(original)
        if index == 0:
            fig.update_yaxes(tickformat=',.2f')
        elif not indices:
            fig.update_xaxes(tickformat=',.2f')
        charts+=fig.to_html(full_html=False,include_plotlyjs=index==0)
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>'+html.escape(method)+' · '+html.escape(turbine)+'</title><style>'
        'body{font:14px/1.6 system-ui;color:#19394b;max-width:1300px;margin:30px auto;padding:0 20px}h1,h2{color:#254b65}'
        '.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}.kpis>div{background:#f5f8f9;border:1px solid #dce7eb;border-radius:10px;padding:15px}.kpis strong,.kpis small{display:block}.kpis strong{font-size:22px;margin:5px 0}'
        '.table{overflow:auto}table{border-collapse:collapse;width:100%;font-size:12px}td,th{padding:9px;border-bottom:1px solid #dce7eb;text-align:right}td:first-child,th:first-child{text-align:left}th{background:#f2f6f7}li{margin:8px 0}pre{white-space:pre-wrap}</style></head><body>'
        '<h1>'+html.escape(method)+' · planificación de inversión</h1><p>'+html.escape(turbine)+' · '+currency_code()+'</p><div class="kpis">'
        +''.join('<div>'+html.escape(label)+'<strong>'+html.escape(_money(value))+'</strong><small>'+html.escape(note)+'</small></div>' for label,value,note in cards)+'</div>'
        +'<p>Partidas incluidas: '+str(result['included'])+' · Fuera del cálculo: '+str(result['excluded'])+' · Saldo informado fuera: '+html.escape(_money(result['excluded_balance']))+'</p>'
        +charts+'<h2>Inversión por mes</h2><div class="table">'+_table_html(monthly)+'</div><h2>Resultados del análisis</h2><div class="table">'+_table_html(detail,indices)+'</div>'
        '<h2>Supuestos utilizados</h2>'+assumptions_html(method,assumptions)+'<h2>Método y alcance</h2><ul>'
        +''.join('<li>'+html.escape(note)+'</li>' for note in notes)+'</ul></body></html>')


def _outputs(method,turbine,result,cards,detail,figures,analysis_tab,notes,assumptions,indices=False,prefix=None,basis_note=None):
    prefix=prefix or 'capital_cash_'+SLUGS[method]
    if basis_note:notes=[*notes,basis_note]
    st.html('<div class="capital-risk-kpis">'+''.join('<div><span>'+html.escape(label)+'</span><strong>'+html.escape(amount(value))+'</strong><small>'+html.escape(note)+'</small></div>' for label,value,note in cards)+'</div>')
    if result['excluded']:
        st.warning(f"{result['excluded']} partidas quedan fuera por falta de fecha o importe calendarizado. Saldo informado: {amount(result['excluded_balance'])}. Este análisis no cubre esos saldos.")
    a,b=st.tabs(['Inversión por mes',analysis_tab])
    with a: st.plotly_chart(figures[0],use_container_width=True,key=prefix+'_monthly',config={'displaylogo':False})
    with b: st.plotly_chart(figures[1],use_container_width=True,key=prefix+'_analysis',config={'displaylogo':False})
    monthly=result['monthly'].copy(); monthly['Mes']=monthly['Mes'].dt.strftime('%Y-%m')
    st.dataframe(monthly,hide_index=True,use_container_width=True,column_config={field:st.column_config.NumberColumn(field+' · '+currency_code(),format='%.2f') for field in monthly if field!='Mes'})
    st.caption('La suma de la inversión propuesta por mes coincide con el total mostrado. '+notes[0])
    st.markdown('##### '+analysis_tab)
    st.dataframe(detail,hide_index=True,use_container_width=True,column_config={field:st.column_config.NumberColumn(field+(' · índice' if indices else ' · '+currency_code()),format='%.4f' if indices else '%.2f') for field in detail.select_dtypes(include='number').columns})
    with st.expander('Supuestos utilizados y método'):
        for note in notes: st.caption(note)
        st.json(assumptions,expanded=False)
        if indices:
            st.caption('Estimadores: [Saltelli y Jansen · implementación de referencia SALib](https://salib.readthedocs.io/en/latest/_modules/SALib/analyze/sobol.html).')
    metadata={'Método':method,'Turbina':turbine,'Moneda':currency_code(),'Supuestos':json.dumps(assumptions,ensure_ascii=False)}
    exported=pd.concat([monthly.assign(**{'Tipo de registro':'Inversión mensual'}),detail.assign(**{'Tipo de registro':'Resultados del análisis'})],ignore_index=True)
    for field,value in metadata.items(): exported[field]=value
    left,right=st.columns(2)
    filename='inversion_'+SLUGS[method]+'_'+turbine.replace(' ','_')+'_'+currency_code()
    with left: st.download_button('Descargar resultados · CSV',exported.to_csv(index=False).encode('utf-8-sig'),file_name=filename+'.csv',mime='text/csv',key=prefix+'_csv',on_click='ignore')
    with right: html_download_button(_report(method,turbine,result,cards,monthly,detail,figures,notes,assumptions,indices).encode('utf-8'),file_name=filename+'.html',key=prefix+'_html',help='Descargar '+method+' con los supuestos aplicados.')


COMMON_NOTES=[
    'Solo se utilizan partidas con fecha e importe calendarizado de la turbina seleccionada. No se imputan saldos fuera del gráfico.',
    'Los supuestos son exploratorios editables; no están calibrados con un historial del proyecto.',
    'Los importes ya están en la moneda del tablero. No se simula tipo de cambio ni se descuenta caja disponible o aportes futuros.',
]


def _stress(cash,turbine,method,prefix=None,state_key=None,basis_note=None):
    prefix=prefix or 'capital_cash_estres';state_key=state_key or method
    saved = applied_inputs(state_key)
    with st.form(prefix+'_form'):
        st.caption('Edita situaciones concretas. El retraso desplaza todas las partidas del escenario; el imprevisto es un porcentaje adicional sobre la base, sin asignarle probabilidad.')
        cases=st.data_editor(saved.get('cases', STRESS_CASES),hide_index=True,use_container_width=True,key=prefix+'_cases',num_rows='fixed',
            column_config={field:st.column_config.NumberColumn(min_value=0.,max_value=12. if field==FACTORS[1] else 50. if field==FACTORS[2] else 200.,step=1. if field==FACTORS[1] else .5,required=True) for field in FACTORS})
        st.form_submit_button('Actualizar simulación',type='primary')
    results,detail=stress_cases(cash,cases)
    names = list(results)
    selected=st.selectbox('Escenario para planificar', names, index=names.index(saved['selected']) if saved.get('selected') in names else len(names)-1, key=prefix+'_selected')
    save_inputs(state_key, cases=cases.copy(), selected=selected)
    result=results[selected]
    cards=[('Base calendarizada',result['base'],'Sin riesgos adicionales'),('Pico mensual',result['peak'],'Mayor desembolso del escenario'),('Inversión propuesta',result['proposed'],selected),('Reserva sobre la base',result['reserve'],'Incremento determinista')]
    comparison=go.Figure(go.Bar(x=detail['Inversión total'],y=detail['Escenario'],orientation='h',marker_color=[TEAL if name==selected else '#cfdae1' for name in detail['Escenario']],hovertemplate='%{y}: %{x:,.2f}<extra></extra>'))
    _chart(comparison,'Inversión total por escenario');comparison.update_yaxes(title_text='',rangemode='normal');comparison.update_xaxes(title_text=currency_code())
    notes=['Prueba determinista: no representa una probabilidad, un percentil ni una predicción.',
        'Total = base × [1 + (sobrecosto + imprevisto + meses de retraso × costo por mes) / 100]. Los impactos son aditivos, sin capitalización.',
        'El retraso es común a todas las partidas del escenario y mueve su fecha de pago; el recargo se paga con cada partida desplazada.',*COMMON_NOTES]
    _outputs(method,turbine,result,cards,detail,[_monthly_chart(result['monthly']),comparison],'Comparación de escenarios',notes,{'Escenario activo':selected,'Escenarios':cases.to_dict('records')},prefix=prefix,basis_note=basis_note)


def _tornado(cash,turbine,method,prefix=None,state_key=None,basis_note=None):
    prefix=prefix or 'capital_cash_tornado';state_key=state_key or method
    saved = applied_inputs(state_key)
    with st.form(prefix+'_form'):
        st.caption('Varía una variable a la vez; las restantes permanecen en referencia. Los extremos no son probabilidades ni percentiles.')
        ranges=st.data_editor(saved.get('ranges', TORNADO_RANGES),hide_index=True,use_container_width=True,disabled=['Variable'],key=prefix+'_ranges',
            column_config={field:st.column_config.NumberColumn(min_value=0.,max_value=200.,required=True) for field in ['Mínimo','Referencia','Máximo']})
        st.form_submit_button('Actualizar simulación',type='primary')
    result,detail,paths=tornado_analysis(cash,ranges)
    names = detail['Variable'].tolist()
    selected=st.selectbox('Variable para revisar por mes', names, index=names.index(saved['selected']) if saved.get('selected') in names else 0, key=prefix+'_selected')
    save_inputs(state_key, ranges=ranges.copy(), selected=selected)
    lower,upper=paths[selected]
    monthly=result['monthly'].set_index('Mes').copy()
    for label,path in [('Inversión con mínimo',lower),('Inversión con máximo',upper)]:
        monthly=monthly.join(path['monthly'].set_index('Mes')['Inversión propuesta'].rename(label),how='outer')
    monthly=monthly.sort_index().fillna(0.)
    monthly['Inversión acumulada']=monthly['Inversión propuesta'].cumsum();result={**result,'monthly':monthly.reset_index()}
    cards=[('Base calendarizada',result['base'],'Sin riesgos adicionales'),('Mayor impacto individual',float(detail['Variación individual'].max()),detail.iloc[0]['Variable']),('Inversión de referencia',result['proposed'],'Todas las variables en referencia'),('Reserva de referencia',result['reserve'],'Incremento sobre la base')]
    center=result['proposed'];fig=go.Figure()
    for field,color,name in [('Inversión con mínimo',TEAL,'Variable en mínimo'),('Inversión con máximo',GOLD,'Variable en máximo')]:
        fig.add_bar(y=detail['Variable'],x=detail[field]-center,orientation='h',name=name,marker_color=color,customdata=detail[field],hovertemplate='%{y}<br>Total: %{customdata:,.2f}<br>Cambio: %{x:,.2f}<extra>%{fullData.name}</extra>')
    fig.update_layout(barmode='relative');_chart(fig,'Sensibilidad de la inversión total');fig.update_yaxes(title_text='',rangemode='normal');fig.update_xaxes(title_text='Cambio respecto de la referencia · '+currency_code());fig.add_vline(x=0,line_color=NAVY)
    notes=['Sensibilidad individual: los extremos y sus variaciones no son percentiles ni una reserva total recomendada.',
        'Se modifica una variable a la vez entre mínimo y máximo manteniendo las demás en referencia. El gráfico ordena por variación de la inversión total.',
        'Un retraso sin costo adicional puede cambiar el calendario aunque no cambie el total. El plan propuesto corresponde a las variables en referencia, no a la suma de extremos.',
        'Los costos son aditivos sobre la base y el retraso desplaza todas las partidas del caso.',*COMMON_NOTES]
    _outputs(method,turbine,result,cards,detail,[_monthly_chart(result['monthly']),fig],'Sensibilidad tornado',notes,{'Variable mensual':selected,'Rangos':ranges.to_dict('records')},prefix=prefix,basis_note=basis_note)


def _sobol_view(cash,turbine,method,prefix=None,state_key=None,basis_note=None):
    prefix=prefix or 'capital_cash_sobol';state_key=state_key or method
    settings,preset,samples,confidence=risk_controls(prefix,sobol=True,state_key=state_key)
    with st.spinner('Evaluando matrices de sensibilidad…'):
        result=_sobol(cash,settings,samples,confidence)
    if basis_note:result=dict(result,basis_note=basis_note)
    save_inputs(state_key, settings=settings, preset=preset, samples=samples, confidence=confidence)
    detail=result['indices']
    st.caption(f"{result['base_samples']:,} muestras base · {result['evaluations']:,} evaluaciones del modelo · {result['samples']:,} trayectorias A/B para el plan · semilla {result['seed']}.")
    st.caption(f"Cobertura del total en la muestra: {result['total_coverage']:.1%}. Cobertura conjunta mensual: {result['path_coverage']:.1%}.")
    cards=[('Base calendarizada',result['base'],'Sin riesgos adicionales'),('Mediana simulada · P50',result['p50'],'Trayectorias de las matrices A/B'),('Inversión propuesta · P'+str(confidence),result['proposed'],'Percentil de necesidad acumulada'),('Reserva sobre la base',result['reserve'],'Incremento simulado')]
    fig=go.Figure()
    if detail['ST'].notna().any():
        for field,color in [('S1',TEAL),('ST',NAVY)]:
            fig.add_scatter(x=detail[field],y=detail['Riesgo'],mode='markers',name=field,marker=dict(color=color,size=10),
                error_x=dict(type='data',symmetric=False,array=np.maximum(0,detail[field+' superior 95 %']-detail[field]),arrayminus=np.maximum(0,detail[field]-detail[field+' inferior 95 %'])),
                hovertemplate='%{y}<br>Índice: %{x:.2%}<extra>%{fullData.name}</extra>')
    else:
        st.info('Los supuestos no generan variación del costo total; los índices Sobol no están definidos.')
    _chart(fig,'Contribución de cada grupo a la incertidumbre del total');fig.update_xaxes(title_text='Fracción de varianza · índice',tickformat='.0%');fig.update_yaxes(title_text='',rangemode='normal')
    notes=['Sobol mide sensibilidad de la inversión total; sus índices no son una probabilidad de sobrecosto ni un presupuesto.',
        'Se generan dos matrices independientes A/B y tres híbridas, sustituyendo un grupo de entradas por vez: sobrecostos, imprevistos y retrasos de las partidas. Se usan estimadores S1 de Saltelli y ST de Jansen.',
        'S1 mide la contribución individual a la varianza; ST incluye interacciones con otros grupos. El modelo actual suma los tres impactos, por lo que no introduce interacciones de costo entre grupos.',
        'Los intervalos del 95 % usan 200 remuestreos bootstrap pareados. No se recortan índices negativos o mayores que uno por error muestral; aumenta las muestras si los intervalos son amplios. Sin varianza no se asignan índices.',
        'El plan usa solo las trayectorias A/B, no las híbridas del estimador. El incremento mensual del percentil acumulado suma exactamente el percentil del total.',
        *_method(result),*COMMON_NOTES]
    assumptions={'Escenario':preset,'Distribuciones':asdict(settings),'Muestras base':samples,'Evaluaciones':result['evaluations'],'Percentil del plan':confidence,'Semilla':result['seed'],'Bootstrap':200}
    _outputs(method,turbine,result,cards,detail,[_figures(result)[0],fig],'Índices Sobol',notes,assumptions,indices=True,prefix=prefix,basis_note=basis_note)


def render_additional_risk(cash,turbine,method,prefix=None,state_key=None,basis_note=None):
    prefix=prefix or 'capital_cash_'+SLUGS[method]
    with st.container(border=True,key=prefix):
        st.markdown('### Simulación de inversión · '+method)
        st.caption(turbine+' · Caja calendarizada y supuestos editables. Mantiene los importes de la fuente publicada.')
        if basis_note:st.caption(basis_note)
        try:
            {'Pruebas de estrés':_stress,'Sensibilidad tornado':_tornado,'Sensibilidad Sobol':_sobol_view}[method](cash,turbine,method,prefix=prefix,state_key=state_key,basis_note=basis_note)
        except (ValueError,TypeError,KeyError) as exc:
            st.info('Revisa los supuestos: '+str(exc))
