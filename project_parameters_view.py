"""Read-only engineering and financial assumptions from the published workbook."""
from pathlib import Path
import json
import re
import streamlit as st
import streamlit.components.v1 as components


def build_parameters_html(data):
    raw=json.dumps({'parameters':data.get('parameters'),'fetched':data.get('fetched','')},ensure_ascii=False,allow_nan=False)
    for old,new in [('<','\\u003c'),('>','\\u003e'),('&','\\u0026')]:raw=raw.replace(old,new)
    template=Path(__file__).with_name('assets').joinpath('project_parameters.html').read_text()
    return re.sub('__PARAMETER_DATA__',lambda _:raw,template)


@st.cache_resource
def parameters_component():
    return components.declare_component('published_project_parameters',path=str(Path(__file__).with_name('assets')/'project_flow_component'))


def render_project_parameters(data):
    if not data.get('parameters'):return None
    html=build_parameters_html(data)
    parameters_component()(html=html,title='Parámetros publicados del proyecto',key='project_parameters_html',default=None)
    st.download_button('Descargar parámetros · HTML',html.encode('utf-8'),file_name='parametros_proyecto.html',mime='text/html',key='project_parameters_export',on_click='ignore')
    return html
