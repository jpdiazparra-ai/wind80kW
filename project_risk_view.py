"""Four shared funding analyses, isolated from the current calendar's settings."""
from pathlib import Path
from minimal_theme import preserve_chart_colors
import streamlit as st
from capital_risk import PRESETS
from project_sources import project_label,project_suffix
from capital_risk_view import METHODS,_render_probabilistic,_run,_figures,_report
from capital_risk_methods_view import render_additional_risk,SLUGS
from capital_risk_summary import resolved_inputs,render_general_download
from capital_risk_state import applied_inputs
from display_currency import currency_code
import pandas as pd

SCOPE=' · Flujos del proyecto'
BASIS='Base: pagos semanales por categoría de la hoja Flujo semanal del nuevo enlace, sin la contingencia de la URL. La contingencia adicional de Monte Carlo se agrega al presupuesto base para obtener el total a solicitar. Se distribuye entre todas las actividades y categorías, incluida Compras, sin volver a simularla. Cada pago se asigna al mes de su fecha. Se analiza la línea base completa, no un saldo pendiente ni ejecución real; no se descuentan aportes ni caja disponible. Los retrasos no representan dependencias técnicas del Gantt.'


def risk_scope(capacity_kw=80):
    return SCOPE if capacity_kw==80 else SCOPE+' · '+project_label(capacity_kw)


def saved_project_inputs(capacity_kw=80):
    scope=risk_scope(capacity_kw)
    return {method:applied_inputs(method+scope) for method in METHODS if applied_inputs(method+scope)}


def monte_snapshot(cash,capacity_kw=80):
    """Keep the horizon KPI tied to Monte Carlo even when another view is active."""
    cfg=resolved_inputs(saved_project_inputs(capacity_kw))['Monte Carlo']
    settings,preset,samples,confidence=(cfg[k] for k in ['settings','preset','samples','confidence'])
    result=dict(_run(cash,settings,samples,confidence),basis_note=BASIS)
    compared={name:_run(cash,settings if name==preset else initial,samples,confidence) for name,initial in PRESETS.items()}
    comparison=pd.DataFrame([{'Escenario':name,'Base':r['base'],'Mediana P50':r['p50'],
        'Inversión propuesta P'+str(confidence):r['proposed'],'Reserva':r['reserve']} for name,r in compared.items()])
    return dict(html=_report(result,comparison,'Flujos del proyecto · '+project_label(capacity_kw),_figures(result),preset),
                result=result,currency=currency_code(),preset=preset)


@preserve_chart_colors()
def render_project_simulations(cash,capacity_kw=80):
    scope=risk_scope(capacity_kw)
    suffix=project_suffix(capacity_kw)
    prefix='project_flow' if capacity_kw==80 else 'project_flow'+suffix
    css=Path(__file__).with_name('assets').joinpath('analysis_option.css').read_text()
    # Reuse the two existing selector/export styles with scoped component keys.
    rules='\n'.join(line for line in css.splitlines() if 'capital_risk_method_selector' in line or 'capital_risk_general_export' in line)
    rules=rules.replace('capital_risk_method_selector','project_flow_risk_method_selector').replace('capital_risk_general_export','project_flow_risk_general_export')
    compact=Path(__file__).with_name('assets').joinpath('project_simulation_compact.css').read_text()
    if capacity_kw!=80:compact+='\n'+compact.replace('.st-key-project_flow_', '.st-key-'+prefix+'_')
    st.html('<style>'+rules+'\n'+compact+'</style>')
    key='project_flow_risk_method'+suffix
    if st.session_state.get(key) not in METHODS:st.session_state[key]=st.session_state.get(key+'_saved',METHODS[0])
    def keep_choice():
        value=st.session_state.get(key)
        if isinstance(value,list):value=value[0] if value else None
        st.session_state[key]=value if value in METHODS else METHODS[0]
    with st.container(key='project_flow_risk_method_selector'):
        method=st.segmented_control('Método de análisis de inversión',METHODS,key=key,on_change=keep_choice,selection_mode='single',width='stretch') or METHODS[0]
    st.session_state[key+'_saved']=method
    export_slot=st.container(key='project_flow_risk_general_export')
    scoped=cash.copy();scoped.attrs['risk_basis_note']=BASIS
    monte=None
    if method=='Monte Carlo':
        monte=_render_probabilistic(scoped,'Flujos del proyecto · '+project_label(capacity_kw),prefix=prefix+'_monte_carlo',return_data=True,
            state_key='Monte Carlo'+scope,basis_note=BASIS)
    else:
        render_additional_risk(scoped,'Flujos del proyecto · '+project_label(capacity_kw),method,prefix=prefix+'_cash_'+SLUGS[method],
            state_key=method+scope,basis_note=BASIS)
    if monte is None:
        try:monte=monte_snapshot(scoped,capacity_kw)
        except (ValueError,TypeError,KeyError):pass
    with export_slot:
        report=render_general_download(scoped,'Flujos del proyecto · '+project_label(capacity_kw),saved_inputs=saved_project_inputs(capacity_kw),key='project_flow_risk_general_html'+suffix)
    return dict(monte=monte,html=report.decode('utf-8') if report else None)
