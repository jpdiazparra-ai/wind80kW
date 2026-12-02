"""One offline HTML file with live view selections and submitted risk results."""
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components


@st.cache_resource
def complete_report_component():
    return components.declare_component('project_complete_report',path=str(Path(__file__).with_name('assets')/'project_complete_component'))


def render_complete_download(flow_html,risk_html,purchases_html,channel,parameters_html=None):
    template=Path(__file__).with_name('assets').joinpath('project_complete_report.html').read_text()
    st.html('''<style>
    .st-key-project_complete_floating_download{position:fixed!important;right:calc(max(18px,env(safe-area-inset-right)) + 128px);bottom:max(18px,env(safe-area-inset-bottom));z-index:1000000;width:205px!important;height:auto!important;padding:0!important}
    .st-key-project_complete_floating_download [data-testid="stVerticalBlock"]{gap:0!important}
    .st-key-project_complete_floating_download iframe{display:block!important;vertical-align:top}
    @media(max-width:480px){.st-key-project_complete_floating_download{width:170px!important;right:calc(max(12px,env(safe-area-inset-right)) + 122px)}}
    @media print{.st-key-project_complete_floating_download{display:none!important}}
    </style>''')
    with st.container(key='project_complete_floating_download'):
        complete_report_component()(flow=flow_html,risk=risk_html,purchases=purchases_html,parameters=parameters_html,
            channel=channel,template=template,key='project_complete_report_export',default=None)
