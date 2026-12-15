"""Project base flow with Monte Carlo reserve and category allocations."""
import json
import re
import math
from uuid import uuid4
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from plotly.offline import get_plotlyjs
from project_category_colors import category_palette,category_helpers
from project_flow_source import load_project_flow
from project_sources import PROJECT_SOURCES,project_capacity,project_label,project_suffix
from display_currency import currency_code,exchange_rate


def project_simulation_cash(data,currency='USD',fx=980.):
    """Simulate original base payments; exclude published and allocated contingency."""
    if currency not in ('USD','CLP') or not math.isfinite(fx) or fx<=0:
        raise ValueError('Moneda o tipo de cambio inválido.')
    rows=data['weekly'].copy()
    rows=rows[~rows['category'].str.strip().str.casefold().eq('contingencia')]
    if not np.isfinite(rows['amount'].to_numpy(float)).all() or rows['amount'].lt(0).any():
        raise ValueError('Los pagos de la simulación deben ser finitos y no negativos.')
    rows=rows[rows['amount'].gt(0)].copy()
    dates=pd.to_datetime(rows['date'],errors='raise')
    result=pd.DataFrame({'ID actividad':rows['category']+' · '+dates.dt.strftime('%Y-%m-%d'),
        'Capas del Archivo':rows['category'],'Concepto / cuota':rows['category'],
        '_month':dates.dt.to_period('M').dt.to_timestamp(),
        'Pendiente validado CLP':np.nan,'Referencia por validar CLP':rows['amount']*(fx if currency=='CLP' else 1.),
        'Saldo pendiente CLP':np.nan})
    result.attrs.update(currency=currency,fx=fx,source=data.get('url',''),capacity_kw=project_capacity(data))
    return result.reset_index(drop=True)


def flow_payload(data):
    from project_release_plan import build_release_plan
    def records(frame):
        result=frame.copy();result['date']=result['date'].dt.strftime('%Y-%m-%d')
        return result.to_dict('records')
    return dict(executionSchedule=data.get('executionSchedule'),releasePlan=build_release_plan(data),capacity_kw=project_capacity(data),categoryColors=category_palette(),weekly=records(data['weekly']),monthly=records(data['monthly']),totals=data['totals'],
        base=data['base'],total=data['total'],fetched=data.get('fetched',''),url=data.get('url',''),issues=data['issues'],
        activities=data.get('activities',[]),detailIssues=data.get('detail_issues',[]),funding=data.get('funding'))


@st.cache_resource
def plotly_library():return get_plotlyjs().replace('</script','<\\/script')


def build_flow_html(payload):
    raw=json.dumps(payload,ensure_ascii=False,allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    template=Path(__file__).with_name('assets').joinpath('project_flow.html').read_text()
    replacements={'RELEASE_CSS':Path(__file__).with_name('assets').joinpath('project_releases.css').read_text(),'RELEASE_JS':Path(__file__).with_name('assets').joinpath('project_releases.js').read_text(),'PROJECT_CAPACITY':project_label(project_capacity(payload)).removesuffix(' kW'),'FLOW_DATA':raw,'PLOTLY_LIBRARY':plotly_library(),'CATEGORY_HELPERS':category_helpers()}
    from html_download import style_html_export
    return style_html_export(re.sub(r'__(RELEASE_CSS|RELEASE_JS|PROJECT_CAPACITY|FLOW_DATA|PLOTLY_LIBRARY|CATEGORY_HELPERS)__',lambda m:replacements[m[1]],template))


@st.cache_resource
def flow_component():
    return components.declare_component('published_project_flow',path=str(Path(__file__).with_name('assets')/'project_flow_component'))


def render_project_flow(refresh_nonce=0):
    st.html('<style>'+Path(__file__).with_name('assets').joinpath('project_selector.css').read_text()+'</style>')
    with st.container(key='project_investment_selector'):
        label=st.radio('Proyecto · Inversión en el tiempo',[*PROJECT_SOURCES,'Ambos'],
            horizontal=True,key='project_investment_capacity',width='stretch')
    capacity_kw={'80 kW':80,'30 kW':30,'Ambos':'both'}[label]
    suffix=project_suffix(capacity_kw)
    channel=st.session_state.setdefault('project_full_report_channel'+suffix,uuid4().hex)
    st.caption('Vista consolidada · 80 + 30 kW · Importes sumados por fecha; actividades y compras identificadas por proyecto.' if capacity_kw=='both'
        else 'Proyecto '+label+' · Flujo, Gantt, compras y simulaciones de su propia planilla publicada.')
    from project_turbine_view import render_project_turbine
    turbine_html=render_project_turbine(channel,capacity_kw)
    try:
        with st.spinner('Leyendo las planillas de ambos proyectos…' if capacity_kw=='both' else 'Leyendo la planilla del proyecto '+label+'…'):
            if capacity_kw=='both':
                from project_combined_flow import combine_project_flows
                data=combine_project_flows([dict(load_project_flow(refresh_nonce),capacity_kw=80),
                    dict(load_project_flow(refresh_nonce,source=PROJECT_SOURCES['30 kW']),capacity_kw=30)])
            else:
                data=load_project_flow(refresh_nonce) if capacity_kw==80 else load_project_flow(refresh_nonce,source=PROJECT_SOURCES[label])
    except Exception as exc:st.error('No se pudo cargar la vista '+label+': '+str(exc));return
    from project_execution_schedule import reprogram_execution
    data=reprogram_execution(dict(data,capacity_kw=capacity_kw))
    st.caption('Ejecución reprogramada desde el 21 de diciembre de 2026 · cinco aportes de capital, el primero al inicio.')
    if data['issues']:st.warning('Revisar conciliación de la publicación: '+' · '.join(data['issues']))
    flow_slot=st.container()
    from project_gantt_view import render_project_gantt
    gantt_slot=st.container()
    from project_risk_view import render_project_simulations
    try:cash=project_simulation_cash(data,currency_code(),exchange_rate())
    except ValueError as exc:st.info('No se pudieron preparar las simulaciones: '+str(exc));return
    with st.expander('Simulaciones de inversión · Monte Carlo y sensibilidad',expanded=False):
        analyses=render_project_simulations(cash,capacity_kw=capacity_kw)
    risk_data=analyses['monte']
    from project_funding_plan import build_funding_plan
    try:plan=build_funding_plan(data,risk_data,currency_code(),exchange_rate())
    except ValueError as exc:st.error('No se pudo distribuir la contingencia: '+str(exc));return
    with gantt_slot:gantt_html=render_project_gantt(plan,report_channel=channel)
    payload=flow_payload(plan);payload['reportChannel']=channel
    if risk_data:
        result=risk_data['result']
        payload['simulation']={k:result[k] for k in ['proposed','base','reserve','confidence','samples','seed']}
        payload['simulation'].update(currency=risk_data['currency'],preset=risk_data['preset'])
    with flow_slot:
        html=build_flow_html(payload)
        flow_component()(html=html,preserveState=True,key='published_project_flow_html'+suffix,default=None)
    from project_purchases_view import render_project_purchases
    purchases_html=render_project_purchases(data,report_channel=channel)
    from project_parameters_view import render_project_parameters
    parameters_html=render_project_parameters(plan)
    from project_complete_report import render_complete_download
    from capital_risk_summary import resolved_inputs
    from project_risk_view import saved_project_inputs
    pdf_context=dict(data=plan,cash=cash,configs=resolved_inputs(saved_project_inputs(capacity_kw)),monte=risk_data,currency=currency_code(),fx=exchange_rate())
    render_complete_download(html,analyses['html'],purchases_html,channel,parameters_html,pdf_context=pdf_context,gantt_html=gantt_html,turbine_html=turbine_html)
