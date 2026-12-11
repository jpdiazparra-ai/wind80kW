"""Published Gantt activities: independent filters, dates and source-only milestones."""
import json
import re
from pathlib import Path
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from project_category_colors import category_palette,category_helpers


def gantt_activities(data,state=None):
    state=state or {};query=str(state.get('search','')).strip().casefold();rows=[]
    for activity in data.get('activities',[]):
        if state.get('category') and activity.get('category')!=state['category']:continue
        if state.get('owner') and activity.get('owner')!=state['owner']:continue
        if query and query not in ' '.join(str(activity.get(k) or '') for k in ['id','label','category','owner','phase']).casefold():continue
        item=dict(activity)
        try:
            start=pd.Timestamp(item.get('start'));end=pd.Timestamp(item.get('end'))
            valid=not pd.isna(start) and not pd.isna(end) and end>=start
        except (ValueError,TypeError):valid=False
        item['dated']=bool(valid)
        item['milestone']=bool(item.get('duration')==0 or re.match(r'^hito\b',str(item.get('label','')),re.I))
        rows.append(item)
    return rows


def build_gantt_html(data,report_channel=None):
    payload=dict(categoryColors=category_palette(),activities=gantt_activities(data),fetched=data.get('fetched',''),issues=data.get('detail_issues',[]),reportChannel=report_channel)
    raw=json.dumps(payload,ensure_ascii=False,allow_nan=False)
    for a,b in [('<','\\u003c'),('>','\\u003e'),('&','\\u0026')]:raw=raw.replace(a,b)
    from html_download import style_html_export
    return style_html_export(Path(__file__).with_name('assets').joinpath('project_gantt.html').read_text().replace('__GANTT_DATA__',raw).replace('__CATEGORY_HELPERS__',category_helpers()))


@st.cache_resource
def gantt_component():
    return components.declare_component('published_project_gantt',path=str(Path(__file__).with_name('assets')/'project_flow_component'))


def render_project_gantt(data,report_channel=None):
    html=build_gantt_html(data,report_channel)
    gantt_component()(html=html,title='Gantt técnico del proyecto',key='project_gantt_html',default=None)
    return html
