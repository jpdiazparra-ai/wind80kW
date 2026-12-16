"""One offline HTML file with live view selections and submitted risk results."""
from pathlib import Path
import base64
import re
from project_sources import project_capacity,project_label,project_suffix,project_code
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import streamlit.components.v1 as components


@st.cache_resource
def complete_report_component():
    return components.declare_component('project_complete_report',path=str(Path(__file__).with_name('assets')/'project_complete_component'))


def render_complete_download(flow_html,risk_html,purchases_html,channel,parameters_html=None,pdf_context=None,gantt_html=None,turbine_html=None):
    template=Path(__file__).with_name('assets').joinpath('project_complete_report.html').read_text()
    capacity_kw=project_capacity((pdf_context or {}).get('data',{}))
    suffix=project_suffix(capacity_kw)
    template=template.replace('Proyecto 80 kW','Proyecto '+project_label(capacity_kw))
    if not turbine_html:
        template=re.sub(r'<a href="#turbine">.*?</a>','',template)
        template=re.sub(r'<section id="turbine">.*?</section>','',template)
    template=template.replace('Turbina V80 · Ensamble CAD','Geometría CAD · '+project_label(capacity_kw))
    from minimal_theme import minimal_html
    template=minimal_html(template)
    # Prepare each offline document before packing; a live-parent style cannot travel with the file.
    flow_html=minimal_html(flow_html)
    risk_html=minimal_html(risk_html,preserve_charts=True)
    purchases_html=minimal_html(purchases_html)
    parameters_html=minimal_html(parameters_html)
    gantt_html=minimal_html(gantt_html)
    turbine_html=minimal_html(turbine_html)
    st.html('''<style>
    .st-key-project_complete_floating_download{position:fixed!important;right:calc(max(18px,env(safe-area-inset-right)) + 128px);bottom:max(18px,env(safe-area-inset-bottom));z-index:1000000;width:360px!important;height:auto!important;padding:0!important}
    .st-key-project_complete_floating_download [data-testid="stVerticalBlock"]{gap:0!important}
    .st-key-project_complete_floating_download iframe{display:block!important;vertical-align:top}
    @media(max-width:600px){.st-key-project_complete_floating_download{width:calc(100vw - 24px)!important;right:12px;bottom:calc(max(18px,env(safe-area-inset-bottom)) + 52px)}}
    @media print{.st-key-project_complete_floating_download{display:none!important}}
    </style>''')
    response_key='project_pptx_export_response'+suffix
    context_key='project_pptx_displayed_context'+suffix
    displayed_context=st.session_state.get(context_key,pdf_context)
    response=st.session_state.get(response_key)
    with st.container(key='project_complete_floating_download'):
        event=complete_report_component()(flow=flow_html,risk=risk_html,purchases=purchases_html,parameters=parameters_html,
            channel=channel,template=template,gantt=gantt_html,turbine=turbine_html,pptxEnabled=bool(pdf_context and pdf_context.get('monte')),
            turbineModelCount=2 if capacity_kw=='both' else 1,capacityKw=project_code(capacity_kw),pptxResult=response,key='project_complete_report_export'+suffix,default=None)
    if pdf_context:st.session_state[context_key]=pdf_context
    if isinstance(event,dict) and event.get('type')=='pptx-request' and event.get('requestId') and event['requestId']!=(response or {}).get('requestId'):
        result={'requestId':event['requestId']}
        try:
            if not displayed_context or not displayed_context.get('monte'):raise ValueError('No hay una simulación válida para el informe.')
            from capital_risk_summary import run_all
            from project_pptx_report import build_project_pptx
            ctx=displayed_context;bundle=run_all(ctx['cash'],ctx['configs'])
            document=build_project_pptx(ctx['data'],event.get('states') or {},ctx['monte'],bundle,ctx['currency'],ctx['fx'])
            result.update(data=base64.b64encode(document).decode('ascii'),filename='Vertical_Axis_Wind_Turbine_informe_V'+project_code(capacity_kw)+'_'+datetime.now(ZoneInfo('America/Santiago')).strftime('%Y-%m-%d')+'.pptx')
        except Exception as error:
            result['error']=str(error)
        st.session_state[response_key]=result
        st.rerun()
