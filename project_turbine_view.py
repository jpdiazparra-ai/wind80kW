"""Project-specific IFC views; both sources retain scale and provenance."""
import base64
import gzip
import json
import hashlib
from pathlib import Path
import re
import numpy as np
import streamlit as st
import streamlit.components.v1 as components
from project_sources import project_label,project_suffix

ROOT=Path(__file__).parent
MODEL=ROOT/'data/project_turbine.json.gz'
AUDIT=ROOT/'data/project_turbine.audit.json'
MODEL_30=ROOT/'data/project_turbine_30.json.gz'
AUDIT_30=ROOT/'data/project_turbine_30.audit.json'
MODEL_STEP=ROOT/'data/project_turbine_80_step.json.gz'
AUDIT_STEP=ROOT/'data/project_turbine_80_step.audit.json'


def model_paths(capacity_kw):
    if capacity_kw==30:return MODEL_30,AUDIT_30
    return (MODEL_STEP,AUDIT_STEP) if MODEL_STEP.exists() else (MODEL,AUDIT)


@st.cache_resource
def _read_model(capacity_kw,revision):
    return json.loads(gzip.decompress(model_paths(capacity_kw)[0].read_bytes()))


def combined_geometry(models):
    """Place both assemblies side by side in meters; no mesh is rescaled."""
    meshes=[];layers=[];sources=[];cursor=0.
    for capacity,data in models:
        bounds=np.asarray(data['metadata']['bounds']);width=bounds[1,0]-bounds[0,0]
        offset=np.array([cursor-bounds[0,0],0.,0.]);prefix=str(capacity)+' kW · '
        sources.append(dict(data['metadata'],capacity_kw=capacity,displayBounds=(bounds+offset).tolist()))
        for original in data['meshes']:
            mesh=dict(original);vertices=np.frombuffer(base64.b64decode(mesh['vertices']),dtype='<f4').reshape(-1,3)
            mesh.update(id=capacity*100_000_000+mesh['id'],originalId=mesh['id'],capacity_kw=capacity,
                layer=prefix+mesh['layer'],assembly=prefix+mesh['assembly'],bounds=(np.asarray(mesh['bounds'])+offset).tolist(),
                vertices=base64.b64encode(np.asarray(vertices+offset,dtype='<f4').tobytes()).decode('ascii'))
            if mesh.get('cad'):
                mesh['cad']=dict(mesh['cad'])
                if mesh['cad'].get('centroid_m') is not None:mesh['cad']['centroid_m']=(np.asarray(mesh['cad']['centroid_m'])+offset).tolist()
            meshes.append(mesh)
        layers.extend(dict(layer,name=prefix+layer['name'],capacity_kw=capacity) for layer in data['layers'])
        cursor+=width+max(4.,width*.3)
    bounds=[np.min([m['bounds'][0] for m in meshes],axis=0).tolist(),np.max([m['bounds'][1] for m in meshes],axis=0).tolist()]
    metadata=dict(capacity_kw='both',filename='Ensambles CAD originales · 80 kW + 30 kW',schema=' / '.join(dict.fromkeys(d['metadata']['schema'] for _,d in models)),
        sourceType='CAD',units='m',bounds=bounds,models=sources,meshes=len(meshes),products=sum(d['metadata']['products'] for _,d in models),
        vertices=sum(d['metadata']['vertices'] for _,d in models),triangles=sum(d['metadata']['triangles'] for _,d in models),
        omitted=[dict(row,capacity_kw=capacity) for capacity,data in models for row in data['metadata']['omitted']],
        sha256=hashlib.sha256(''.join(d['metadata']['sha256'] for _,d in models).encode()).hexdigest())
    return dict(metadata=metadata,layers=layers,meshes=meshes)


@st.cache_resource
def _assets(revision,capacity_kw=80):
    capacities=[80,30] if capacity_kw=='both' else [capacity_kw]
    data=[(capacity,_read_model(capacity,model_paths(capacity)[0].stat().st_mtime_ns)) for capacity in capacities]
    if capacity_kw=='both':
        geometry=combined_geometry(data);packed=gzip.compress(json.dumps(geometry,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=6,mtime=0)
    else:
        geometry=data[0][1];packed=model_paths(capacity_kw)[0].read_bytes()
    metadata=dict(geometry['metadata'],capacity_kw=capacity_kw)
    return base64.b64encode(packed).decode('ascii'),dict(metadata=metadata,layers=geometry['layers']),(ROOT/'simulation_v2/assets/vendor/three.r158.min.js').read_text().replace('</script','<\\/script')


def build_turbine_html(channel=None,capacity_kw=80):
    capacities=[80,30] if capacity_kw=='both' else [capacity_kw]
    packed,audit,library=_assets(tuple(model_paths(c)[0].stat().st_mtime_ns for c in capacities),capacity_kw)
    data=json.dumps(dict(metadata=audit['metadata'],layers=audit['layers'],reportChannel=channel),ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    label=project_label(capacity_kw)
    title='Turbinas 80 y 30 kW · Ensambles CAD' if capacity_kw=='both' else 'Turbina V'+str(capacity_kw)+' · Ensamble '+audit['metadata'].get('sourceType','IFC')
    intro='Dos diseños, una lectura de inversión. Explora ambos ensambles a escala común y selecciona sus conjuntos para reconocer el origen de cada componente.' if capacity_kw=='both' else 'Reconoce el diseño que sustenta la inversión de '+label+'. Explora su ensamble CAD, revisa los conjuntos y vincula la lectura técnica con su programación y presupuesto.'
    replacements={'TURBINE_META':data,'TURBINE_GEOMETRY':packed,'THREE_LIBRARY':library,'TURBINE_VIEWER':(ROOT/'assets/project_turbine.js').read_text(),
        'CAD_METRICS':(ROOT/'assets/project_cad_metrics.js').read_text(),
        'CAD_ANALYSIS':(ROOT/'assets/project_cad_analysis.js').read_text(), 'CAD_STYLE':(ROOT/'assets/project_cad_analysis.css').read_text(),
        'MODEL_TITLE':title,'MODEL_INTRO':intro,'MODEL_LABEL':label}
    from minimal_theme import minimal_html
    return minimal_html(re.sub(r'__(TURBINE_META|TURBINE_GEOMETRY|THREE_LIBRARY|TURBINE_VIEWER|CAD_METRICS|CAD_ANALYSIS|CAD_STYLE|MODEL_TITLE|MODEL_INTRO|MODEL_LABEL)__',lambda m:replacements[m[1]],(ROOT/'assets/project_turbine.html').read_text()))


@st.cache_resource
def turbine_component():
    return components.declare_component('published_project_turbine',path=str(ROOT/'assets/project_flow_component'))


def render_project_turbine(channel=None,capacity_kw=80):
    capacities=[80,30] if capacity_kw=='both' else [capacity_kw]
    if any(not model_paths(c)[0].exists() for c in capacities):
        st.info('La geometría CAD del proyecto seleccionado todavía no está disponible.');return None
    html=build_turbine_html(channel,capacity_kw)
    turbine_component()(html=html,title='Geometría CAD · '+project_label(capacity_kw),key='project_turbine_html'+project_suffix(capacity_kw),default=None)
    return html
