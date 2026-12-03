"""Procurement register, linked to the published project's Gantt activities."""
import json
import re
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components


def purchase_payload(data):
    return dict(rows=data.get('purchases',[]),issues=data.get('purchase_issues',[]),
        fetched=data.get('fetched',''),source=data.get('url',''))


def build_purchases_html(payload):
    from project_flow_view import plotly_library
    raw=json.dumps(payload,ensure_ascii=False,allow_nan=False)
    for old,new in [('<','\\u003c'),('>','\\u003e'),('&','\\u0026'),('\u2028','\\u2028'),('\u2029','\\u2029')]:raw=raw.replace(old,new)
    template=Path(__file__).with_name('assets').joinpath('project_purchases.html').read_text()
    replacements={'PURCHASE_DATA':raw,'PLOTLY_LIBRARY':plotly_library(),
        'PURCHASE_SENSITIVITY':'\n'.join(Path(__file__).with_name('assets').joinpath(name).read_text() for name in ['purchase_sensitivity.js','purchase_sensitivity_view.js'])}
    return re.sub(r'__(PURCHASE_DATA|PLOTLY_LIBRARY|PURCHASE_SENSITIVITY)__',lambda m:replacements[m[1]],template)


@st.cache_resource
def purchases_component():
    return components.declare_component('published_project_purchases',path=str(Path(__file__).with_name('assets')/'project_flow_component'))


def render_project_purchases(data,report_channel=None):
    if not data.get('purchases'):
        st.info('No se encontró detalle de la hoja Despiece de compras en la publicación.');return
    payload=purchase_payload(data)
    payload['reportChannel']=report_channel
    html=build_purchases_html(payload)
    purchases_component()(html=html,title='Despiece de compras · registro técnico',key='project_purchases_html',default=None)
    st.download_button('Descargar despiece de compras · HTML',html.encode('utf-8'),file_name='despiece_compras_proyecto.html',
        mime='text/html',key='project_purchases_export',on_click='ignore')
    return html
