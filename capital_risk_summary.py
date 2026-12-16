"""Consolidated, scoped cash-risk report with conditional sensitivity maps."""
import html
import json
import re
from pathlib import Path
from dataclasses import asdict

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from capital_risk import PRESETS
from capital_risk_methods import FACTORS, STRESS_CASES, TORNADO_RANGES, stress_cases, tornado_analysis
from capital_risk_state import KEY
from risk_assumptions_html import assumptions_collection_html
from capital_risk_view import _run, _figures, _chart, _method, NAVY, TEAL, GOLD
from capital_risk_methods_view import _sobol
from display_currency import currency_code
from html_download import html_download_button

METHODS = ['Monte Carlo', 'Pruebas de estrés', 'Sensibilidad tornado', 'Sensibilidad Sobol']


def resolved_inputs(saved):
    defaults = {
        'Monte Carlo': dict(settings=PRESETS['Referencia'],preset='Referencia',samples=5000,confidence=80),
        'Pruebas de estrés': dict(cases=STRESS_CASES.copy(),selected='Problemas simultáneos'),
        'Sensibilidad tornado': dict(ranges=TORNADO_RANGES.copy(),selected=FACTORS[0]),
        'Sensibilidad Sobol': dict(settings=PRESETS['Referencia'],preset='Referencia',samples=2048,confidence=80),
    }
    return {method: {**defaults[method], **saved.get(method, {}),
        'origin': 'Últimos supuestos aplicados' if method in saved else 'Valores iniciales · análisis aún no aplicado'} for method in METHODS}


def sensitivity_maps(base_total, ranges, paths):
    """A conditional total-cost grid and signed OAT monthly cash shifts."""
    values = ranges.set_index('Variable')
    overrun = np.unique(np.linspace(values.loc[FACTORS[0],'Mínimo'], values.loc[FACTORS[0],'Máximo'],9))
    delays = np.arange(int(values.loc[FACTORS[1],'Mínimo']),int(values.loc[FACTORS[1],'Máximo'])+1)
    delay_cost = float(values.loc[FACTORS[2],'Referencia'])
    incident = float(values.loc[FACTORS[3],'Referencia'])
    grid = base_total*(1+(overrun[:,None]+incident+delays[None,:]*delay_cost)/100)
    months = pd.DatetimeIndex(sorted(set().union(*(set(case['monthly']['Mes']) for pair in paths.values() for case in pair))))
    impacts = []
    for factor in FACTORS:
        lower,upper = paths[factor]
        series = [case['monthly'].set_index('Mes')['Inversión propuesta'].reindex(months,fill_value=0.) for case in [lower,upper]]
        impacts.append((series[1]-series[0]).to_numpy())
    matrix = pd.DataFrame(impacts,index=FACTORS,columns=months)
    return dict(overrun=overrun,delays=delays,totals=grid,monthly=matrix,
        delay_cost=delay_cost,incident=incident)


def run_all(cash, configs):
    mc=configs['Monte Carlo']; sb=configs['Sensibilidad Sobol']
    monte=_run(cash,mc['settings'],mc['samples'],mc['confidence'],'random')
    scenarios,stress_table=stress_cases(cash,configs['Pruebas de estrés']['cases'])
    selected=configs['Pruebas de estrés']['selected']
    if selected not in scenarios:
        raise ValueError('El escenario de estrés seleccionado no existe entre los supuestos aplicados.')
    stress=scenarios[selected]
    tornado,tornado_table,paths=tornado_analysis(cash,configs['Sensibilidad tornado']['ranges'])
    sobol=_sobol(cash,sb['settings'],sb['samples'],sb['confidence'])
    results=dict(zip(METHODS,[monte,stress,tornado,sobol]))
    if cash.attrs.get('risk_basis_note'):
        results['Monte Carlo']=dict(monte,basis_note=cash.attrs['risk_basis_note'])
        results['Sensibilidad Sobol']=dict(sobol,basis_note=cash.attrs['risk_basis_note'])
    kinds=[f"Percentil P{mc['confidence']} · {mc['preset']}", 'Escenario determinista · '+selected,
        'Referencia determinista · una variable a la vez', f"Percentil P{sb['confidence']} · trayectorias A/B"]
    comparison=pd.DataFrame([{'Método':method,'Interpretación':kind,'Base calendarizada':value['base'],
        'Inversión del plan':value['proposed'],'Reserva sobre la base':value['reserve'],
        'Supuestos':configs[method]['origin']} for (method,value),kind in zip(results.items(),kinds)])
    series={method:value['monthly'].set_index('Mes')['Inversión propuesta'] for method,value in results.items()}
    monthly=pd.DataFrame(series).sort_index().fillna(0.)
    monthly.insert(0,'Base calendarizada',monte['monthly'].set_index('Mes')['Base calendarizada'].reindex(monthly.index,fill_value=0.))
    monthly.index.name='Mes'
    return dict(results=results,comparison=comparison,monthly=monthly.reset_index(),stress_table=stress_table,
        stress_monthly=pd.concat([value['monthly'].assign(Escenario=name) for name,value in scenarios.items()],ignore_index=True),
        tornado_table=tornado_table,maps=sensitivity_maps(monte['base'],configs['Sensibilidad tornado']['ranges'],paths),configs=configs)


def map_figures(bundle, currency):
    maps=bundle['maps']
    total=go.Figure(go.Heatmap(x=maps['delays'],y=maps['overrun'],z=maps['totals'],
        colorscale=[[0,'#edf5f5'],[.5,'#78afa6'],[1,'#254b65']],colorbar=dict(title=currency,tickformat=',.2f'),
        hovertemplate='Sobrecosto: %{y:.2f} %<br>Retraso: %{x} meses<br>Inversión total: %{z:,.2f} '+currency+'<extra></extra>'))
    total.update_layout(title='Mapa de sensibilidad · inversión total',height=400,margin=dict(l=75,r=25,t=55,b=60),
        xaxis=dict(title='Retraso común · meses',dtick=1),yaxis=dict(title='Sobrecosto · %'),separators=',.',font=dict(color=NAVY))
    matrix=maps['monthly']
    monthly=go.Figure(go.Heatmap(x=[date.strftime('%Y-%m') for date in matrix.columns],y=matrix.index,z=matrix.to_numpy(),
        zmid=0,colorscale=[[0,'#26837b'],[.5,'#f6f8f9'],[1,'#b96b39']],colorbar=dict(title=currency,tickformat=',.2f'),
        hovertemplate='%{y}<br>%{x}<br>Cambio máximo − mínimo: %{z:,.2f} '+currency+'<extra></extra>'))
    monthly.update_layout(title='Mapa de sensibilidad · impacto por mes',height=370,margin=dict(l=225,r=25,t=55,b=70),
        xaxis=dict(title='Mes'),yaxis=dict(autorange='reversed'),separators=',.',font=dict(color=NAVY))
    return total,monthly


def _formatted(value, currency=None):
    if pd.isna(value):
        return 'Sin informar'
    text=f'{value:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return (('US$ ' if currency == 'USD' else '$ ') if currency else '')+text


def _table(frame,currency,indices=False):
    shown=frame.copy()
    for field in shown.select_dtypes(include='datetime').columns:
        shown[field]=shown[field].dt.strftime('%Y-%m')
    if indices:
        fmt=lambda value: 'Sin variación' if pd.isna(value) else _formatted(value*100)+' %'
    else:
        fmt=lambda value: _formatted(value,currency)
    return '<div class="table">'+shown.to_html(index=False,border=0,formatters={field:fmt for field in shown.select_dtypes(include='number').columns},na_rep='Sin variación' if indices else 'Sin informar')+'</div>'


def _serial_configs(configs):
    result={}
    for method,config in configs.items():
        result[method]={field: asdict(value) if field == 'settings' else value.to_dict('records') if isinstance(value,pd.DataFrame) else value for field,value in config.items()}
    return result


def investment_comparison_html(comparison, currency):
    """Chart presentation only: preserve the summary's base, reserve and totals."""
    if comparison.empty:
        return '<p>No hay resultados para comparar.</p>'
    maximum=float(comparison['Inversión del plan'].max())
    max_reserve=max(0.,float(comparison['Reserva sobre la base'].max()))
    base=float(comparison['Base calendarizada'].iloc[0])
    anchors={'Monte Carlo':'monte-carlo','Pruebas de estrés':'estres',
        'Sensibilidad tornado':'tornado','Sensibilidad Sobol':'sobol'}
    rows=[]
    for _,row in comparison.iterrows():
        total=float(row['Inversión del plan']); reserve=float(row['Reserva sobre la base']); initial=float(row['Base calendarizada'])
        reserve_note='Reserva '+_formatted(reserve,currency)+(' · '+_formatted(reserve/initial*100)+' % sobre la base' if initial>0 else '')
        total_text=html.escape(_formatted(total,currency),quote=True)
        reserve_text=html.escape(_formatted(reserve,currency),quote=True)
        description=html.escape(str(row['Método'])+': base '+_formatted(initial,currency)+', reserva '+_formatted(reserve,currency)+', total '+_formatted(total,currency),quote=True)
        rows.append('<article class="ric-row" data-base="'+str(initial)+'" data-reserve="'+str(reserve)+'" data-total="'+str(total)+'" data-total-text="'+total_text+'" data-reserve-text="'+reserve_text+'" data-reserve-note="'+html.escape(reserve_note,quote=True)+'">'
            '<div class="ric-row-head"><div class="ric-method"><a href="#'+anchors.get(row['Método'],'comparacion')+'">'+html.escape(str(row['Método']))+'<span aria-hidden="true"> ↗</span></a><small>'+html.escape(str(row['Interpretación']))+'</small></div>'
            '<div class="ric-amount"><strong class="ric-value">'+total_text+'</strong><small class="ric-note">'+html.escape(reserve_note)+'</small></div></div>'
            '<div class="ric-track" role="img" title="'+description+'" aria-label="'+description+'"><span class="ric-base" style="width:'+str(initial/maximum*100 if maximum else 0)+'%"></span><span class="ric-reserve" style="width:'+str(reserve/maximum*100 if maximum else 0)+'%"></span></div></article>')
    replacements={'CURRENCY':html.escape(currency),'BASE':html.escape(_formatted(base,currency)),
        'ZERO':html.escape(_formatted(0,currency)),'MAXIMUM':html.escape(_formatted(maximum,currency)),
        'ROWS':''.join(rows),'MAX_TOTAL':str(maximum),'MAX_RESERVE':str(max_reserve),
        'TOTAL_TEXT':json.dumps(_formatted(maximum,currency),ensure_ascii=False),
        'RESERVE_TEXT':json.dumps(_formatted(max_reserve,currency),ensure_ascii=False)}
    template=Path(__file__).with_name('assets').joinpath('investment_comparison.html').read_text()
    return re.sub(r'__(CURRENCY|BASE|ZERO|MAXIMUM|ROWS|MAX_TOTAL|MAX_RESERVE|TOTAL_TEXT|RESERVE_TEXT)__',lambda match:replacements[match.group(1)],template)


def _build_general_report_document(bundle,turbine,currency):
    result=bundle['results']; monte=result['Monte Carlo']; configs=bundle['configs']
    charts=[]
    def chart(figure):
        charts.append(figure)
        return figure.to_html(full_html=False,include_plotlyjs=len(charts)==1,config={'displaylogo':False,'responsive':True})
    def section(key,title,content):
        return '<section id="'+key+'"><h2>'+html.escape(title)+'</h2>'+content+'</section>'
    comparison_html=investment_comparison_html(bundle['comparison'],currency)
    timeline=go.Figure()
    for field,color in zip(bundle['monthly'].columns[1:],['#b1c1cc',TEAL,GOLD,'#8199a9',NAVY]):
        timeline.add_scatter(x=bundle['monthly']['Mes'],y=bundle['monthly'][field],mode='lines+markers',name=field,line=dict(color=color),hovertemplate='%{y:,.2f}<extra>%{fullData.name}</extra>')
    timeline.update_layout(title='Planes de inversión por mes',height=380,yaxis=dict(title=currency,tickformat=',.2f'),xaxis=dict(tickformat='%b %Y'),separators=',.',hovermode='x unified',font=dict(color=NAVY),legend=dict(orientation='h'),margin=dict(l=60,r=20,t=55,b=55))
    total_map,month_map=map_figures(bundle,currency)
    ref=bundle['configs']['Sensibilidad tornado']['ranges'].set_index('Variable')
    map_note=('El mapa cruza sobrecosto y retraso común, manteniendo el imprevisto en '+_formatted(float(ref.loc[FACTORS[3],'Referencia']))+' % y el costo por mes de retraso en '+_formatted(float(ref.loc[FACTORS[2],'Referencia']))+' %. Usa los rangos aplicados en tornado. Cada celda es un escenario determinista; no representa una probabilidad.')
    monthly_note='El mapa mensual muestra el gasto con una variable en máximo menos el gasto con esa misma variable en mínimo, manteniendo las demás en referencia. Un valor negativo indica caja desplazada a otro mes; no implica un ahorro total. Las filas no se suman entre sí.'
    body=section('comparacion','Comparación general', '<p>Los cuatro análisis usan la misma base calendarizada. Sus totales tienen interpretaciones diferentes: no se suman ni se promedian para obtener un presupuesto.</p>'+_table(bundle['comparison'],currency)+comparison_html+chart(timeline)+_table(bundle['monthly'],currency))
    body+=section('mapas','Mapas de sensibilidad','<p>'+html.escape(map_note)+'</p>'+chart(total_map)+'<p>'+html.escape(monthly_note)+'</p>'+chart(month_map))
    mcfigures=_figures(monte)
    for fig in mcfigures:
        fig.update_layout(separators=',.')
    mcfigures[0].update_yaxes(tickformat=',.2f')
    mcfigures[0].update_traces(hovertemplate='%{y:,.2f}<extra>%{fullData.name}</extra>')
    mcfigures[1].update_xaxes(tickformat=',.2f')
    mcfigures[1].update_traces(hovertemplate='Total: %{x:,.2f}<br>Frecuencia: %{y:.1%}<extra></extra>')
    coverage=lambda value: '<p>Cobertura del total en la muestra: '+_formatted(value['total_coverage']*100)+' % · Cobertura conjunta mensual: '+_formatted(value['path_coverage']*100)+' %. La caja no utilizada se conserva entre meses.</p>'
    mcinfo='<p>'+str(monte['samples'])+' simulaciones · P'+str(int(monte['confidence']))+' · Semilla '+str(monte['seed'])+'</p>'+coverage(monte)
    body+=section('monte-carlo','Monte Carlo',mcinfo+''.join(chart(fig) for fig in mcfigures)+_table(monte['monthly'],currency))
    body+=section('estres','Pruebas de estrés','<p>Sin probabilidades asignadas. Escenario activo: '+html.escape(configs['Pruebas de estrés']['selected'])+'.</p>'+_table(bundle['stress_table'],currency)+'<h3>Calendario de todos los escenarios de estrés</h3>'+_table(bundle['stress_monthly'],currency))
    tornado=go.Figure()
    data=bundle['tornado_table']; center=result['Sensibilidad tornado']['proposed']
    for field,color,label in [('Inversión con mínimo',TEAL,'Mínimo'),('Inversión con máximo',GOLD,'Máximo')]:
        tornado.add_bar(y=data['Variable'],x=data[field]-center,orientation='h',name=label,marker_color=color,customdata=data[field],hovertemplate='%{y}<br>Total: %{customdata:,.2f}<br>Cambio: %{x:,.2f}<extra>%{fullData.name}</extra>')
    tornado.update_layout(title='Sensibilidad individual de la inversión total',barmode='relative',height=370,xaxis=dict(title='Cambio respecto de la referencia · '+currency,tickformat=',.2f'),separators=',.',margin=dict(l=225,r=25,t=55,b=60),font=dict(color=NAVY));tornado.add_vline(x=0,line_color=NAVY)
    body+=section('tornado','Sensibilidad tornado','<p>Una variable a la vez. El plan corresponde a la referencia; los extremos no son percentiles.</p>'+chart(tornado)+_table(data,currency)+_table(result['Sensibilidad tornado']['monthly'],currency))
    sobol=result['Sensibilidad Sobol']; indices=sobol['indices']; influence=go.Figure()
    for field,color in [('S1',TEAL),('ST',NAVY)]:
        influence.add_scatter(x=indices[field],y=indices['Riesgo'],mode='markers',name=field,marker=dict(color=color,size=11),error_x=dict(type='data',symmetric=False,array=np.maximum(0,indices[field+' superior 95 %']-indices[field]),arrayminus=np.maximum(0,indices[field]-indices[field+' inferior 95 %'])),hovertemplate='%{y}<br>Índice: %{x:.2%}<extra>%{fullData.name}</extra>')
    influence.update_layout(title='Sobol · contribución a la varianza de la inversión total',height=340,xaxis=dict(tickformat='.0%',title='Fracción de varianza'),margin=dict(l=135,r=25,t=55,b=55),font=dict(color=NAVY),separators=',.')
    sbinfo='<p>'+str(sobol['base_samples'])+' muestras base · '+str(sobol['evaluations'])+' evaluaciones · '+str(sobol['samples'])+' trayectorias A/B para el plan · P'+str(int(sobol['confidence']))+' · Semilla '+str(sobol['seed'])+'.</p>'+coverage(sobol)
    body+=section('sobol','Sensibilidad Sobol',sbinfo+'<p>S1 mide contribución individual; ST incluye interacciones. Intervalos del 95 % con 200 remuestreos bootstrap. Son índices de varianza, no probabilidades. El modelo actual suma los impactos entre grupos; las diferencias S1/ST pueden reflejar error muestral. Sin varianza los índices no están definidos.</p>'+chart(influence)+_table(indices,currency,indices=True)+_table(sobol['monthly'],currency))
    assumptions=_serial_configs(configs)
    body+=section('supuestos','Supuestos y alcance','<p>Se usan los últimos supuestos aplicados en cada análisis. Los métodos aún no abiertos usan valores iniciales identificados en la comparación. Se recalculan todos sobre la selección actual de turbina y moneda; no se mezclan resultados de selecciones anteriores.</p>'+assumptions_collection_html(assumptions)+'<ul>'+''.join('<li>'+html.escape(note)+'</li>' for note in _method(monte))+'</ul>')
    nav=''.join('<a href="#'+key+'">'+label+'</a>' for key,label in [('comparacion','Comparación'),('mapas','Mapas'),('monte-carlo','Monte Carlo'),('estres','Estrés'),('tornado','Tornado'),('sobol','Sobol'),('supuestos','Supuestos')])
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Informe general de simulaciones · '+html.escape(turbine)+'</title><style>'
        ':root{color:#19394b;font:14px/1.6 system-ui}body{margin:0;background:#f4f7f9}main{max-width:1350px;margin:auto;padding:24px}header{background:#19394b;color:white;border-radius:14px;padding:28px}header h1{margin:0 0 8px;font-size:28px}nav{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0}nav a{background:white;border:1px solid #dce7eb;border-radius:8px;padding:8px 14px;color:#254b65;text-decoration:none}section{padding:24px;background:white;border:1px solid #dce7eb;border-radius:12px;margin-bottom:20px;scroll-margin-top:15px}h2{margin-top:0;color:#254b65}.table{overflow:auto;margin:15px 0}table{width:100%;border-collapse:collapse;font-size:12px}td,th{padding:9px 11px;border-bottom:1px solid #e1e9ec;text-align:right;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{background:#f2f6f7}pre{white-space:pre-wrap;font-size:12px;background:#f5f8f9;padding:18px;border-radius:8px}li{margin:7px 0}@media(max-width:650px){main{padding:12px}section{padding:14px}header{padding:20px}header h1{font-size:23px}}</style></head><body><main><header><h1>Informe general de simulaciones</h1><div>'+html.escape(turbine)+' · '+currency+' · Base calendarizada: '+html.escape(_formatted(monte['base'],currency))+'</div><div>Partidas incluidas: '+str(monte['included'])+' · Fuera del cálculo: '+str(monte['excluded'])+' · Saldo informado fuera: '+html.escape(_formatted(monte['excluded_balance'],currency))+'</div></header><nav>'+nav+'</nav>'+body+'</main></body></html>')


def build_general_report(bundle,turbine,currency):
    from minimal_theme import minimal_html
    return minimal_html(_build_general_report_document(bundle,turbine,currency),preserve_charts=True)


@st.cache_data(show_spinner=False,max_entries=8)
def _download_data(cash,configs,turbine,currency,theme_revision=3):
    # Versioned by source: assumptions now use labelled tables in every export.
    return build_general_report(run_all(cash,configs),turbine,currency).encode('utf-8')


def render_general_download(cash,turbine,saved_inputs=None,key='capital_risk_general_html'):
    left,right=st.columns([3,2],vertical_alignment='center')
    with left:
        st.markdown('**Informe general de simulaciones**')
        st.caption(turbine+' · Los cuatro análisis, resultados mensuales y mapas de sensibilidad. Usa los últimos supuestos aplicados; los métodos aún no abiertos usan sus valores iniciales.')
    try:
        configs=resolved_inputs(st.session_state.get(KEY,{}) if saved_inputs is None else saved_inputs)
        data=_download_data(cash,configs,turbine,currency_code())
    except (ValueError,TypeError,KeyError) as exc:
        with right: st.info('El informe general requiere supuestos válidos: '+str(exc))
        return
    with right:
        html_download_button(data,label='↓ Descargar simulaciones HTML',help='Informe de los cuatro métodos y sus últimos supuestos aplicados.',file_name='informe_general_simulaciones_'+turbine.replace(' ','_')+'_'+currency_code()+'.html',key=key)
    return data
