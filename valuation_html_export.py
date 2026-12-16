"""Offline export of the active valuation tab, including complete native tables.

Context-local adapters record the exact data/figures passed to Streamlit. They
never replace Streamlit globally or change another session's render functions.
"""
import base64
import re
from copy import deepcopy
from contextlib import contextmanager
from contextvars import ContextVar
from itertools import count
from pathlib import Path

import pandas as pd
from pandas.io.formats.style import Styler
import streamlit as st
import streamlit.components.v1 as components
from plotly.offline import get_plotlyjs

_SCOPE = ContextVar('valuation_html_export_scope', default=None)
ROOT = Path(__file__).parent


@contextmanager
def export_scope():
    token = _SCOPE.set(count(1))
    try:
        yield
    finally:
        _SCOPE.reset(token)


def _payload(kind, text):
    packed=base64.b64encode(text.encode('utf-8')).decode('ascii')
    st.html(f'<span hidden data-valuation-export="{kind}" data-payload="{packed}"></span>')


def export_dataframe(data=None, *args, **kwargs):
    sequence=_SCOPE.get()
    if sequence is None:
        return st.dataframe(data,*args,**kwargs)
    labels={name:config['label'] for name,config in kwargs.get('column_config',{}).items() if isinstance(config,dict) and config.get('label')}
    if isinstance(data,Styler):
        styled=deepcopy(data)
        if labels:styled=styled.relabel_index([labels.get(name,name) for name in styled.data.columns],axis='columns')
        if kwargs.get('hide_index'):styled=styled.hide(axis='index')
        table=styled.to_html()
    else:
        frame=data if isinstance(data,pd.DataFrame) else pd.DataFrame(data)
        table=frame.rename(columns=labels).to_html(index=not kwargs.get('hide_index',False),border=0,na_rep='Sin informar',escape=True)
    with st.container(key='v80_export_table_'+str(next(sequence))):
        from minimal_theme import minimal_html
        _payload('table',minimal_html(table))
        return st.dataframe(data,*args,**kwargs)


def export_plotly_chart(figure_or_data,*args,**kwargs):
    from minimal_theme import neutral_figure
    figure_or_data=neutral_figure(figure_or_data)
    sequence=_SCOPE.get()
    if sequence is None:
        return st.plotly_chart(figure_or_data,*args,**kwargs)
    import plotly.graph_objects as go
    figure=figure_or_data if hasattr(figure_or_data,'to_json') else go.Figure(figure_or_data)
    with st.container(key='v80_export_chart_'+str(next(sequence))):
        _payload('chart',figure.to_json())
        return st.plotly_chart(figure_or_data,*args,**kwargs)


@st.cache_resource
def _component():
    return components.declare_component('valuation_active_tab_html',path=str(ROOT/'assets/valuation_html_component'))


@st.cache_resource
def _export_assets():
    files=['valuation.css','results80.css','commercial80.css','projection_matrix.css',
           'market_study.css','analysis_option.css','capital_detail.css']
    css='\n'.join((ROOT/'assets'/name).read_text() for name in files)
    css=re.sub(r'\.st-key-option4_valuation(?![A-Za-z0-9_])','.st-key-option4_valuation80',css)
    from minimal_theme import neutral_css
    return neutral_css(css),get_plotlyjs()


def render_tab_download(model,tabs,currency,fx,year,render_id):
    css,plotly=_export_assets()
    st.html('''<style>
    .st-key-valuation80_html_download{position:fixed!important;
      right:calc(max(18px,env(safe-area-inset-right)) + 288px);
      bottom:max(18px,env(safe-area-inset-bottom));z-index:1000000;
      width:156px!important;height:40px!important;}
    .st-key-valuation80_html_download iframe{display:block;height:40px}
    @media(max-width:600px){.st-key-valuation80_html_download{
      right:max(18px,env(safe-area-inset-right));
      bottom:calc(max(18px,env(safe-area-inset-bottom)) + 52px);}}
    @media print{.st-key-valuation80_html_download{display:none!important}}
    </style>''')
    with st.container(key='valuation80_html_download'):
        _component()(tabs=tabs,css=css,plotly=plotly,
            metadata={'company':'Ventorq Technologies','currency':currency,'fx':fx,'year':str(year),
                      'scenario':model['scenario'],'fetched':model['fetched_at'],'renderId':render_id},
            key='valuation80_active_tab_html',default=None)
