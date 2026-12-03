"""First project panel: audited, compressed geometry of the user's current IFC."""
import base64
import json
from pathlib import Path
import re
import streamlit as st
import streamlit.components.v1 as components

ROOT=Path(__file__).parent
MODEL=ROOT/'data/project_turbine.json.gz'
AUDIT=ROOT/'data/project_turbine.audit.json'

@st.cache_resource
def _assets(revision):
    return base64.b64encode(MODEL.read_bytes()).decode('ascii'),json.loads(AUDIT.read_text()),(ROOT/'simulation_v2/assets/vendor/three.r158.min.js').read_text().replace('</script','<\\/script')

def build_turbine_html(channel=None):
    packed,audit,library=_assets((MODEL.stat().st_mtime_ns,AUDIT.stat().st_mtime_ns))
    data=json.dumps(dict(metadata=audit['metadata'],layers=audit['layers'],reportChannel=channel),ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    replacements={'TURBINE_META':data,'TURBINE_GEOMETRY':packed,'THREE_LIBRARY':library,'TURBINE_VIEWER':(ROOT/'assets/project_turbine.js').read_text()}
    return re.sub(r'__(TURBINE_META|TURBINE_GEOMETRY|THREE_LIBRARY|TURBINE_VIEWER)__',lambda m:replacements[m[1]],(ROOT/'assets/project_turbine.html').read_text())

@st.cache_resource
def turbine_component():
    return components.declare_component('published_project_turbine',path=str(ROOT/'assets/project_flow_component'))

def render_project_turbine(channel=None):
    if not MODEL.exists() or not AUDIT.exists():
        st.info('La geometría del nuevo ensamble IFC todavía no está disponible.');return None
    html=build_turbine_html(channel)
    turbine_component()(html=html,title='Turbina V80 · IFC 03-12-26',key='project_turbine_html',default=None)
    return html
