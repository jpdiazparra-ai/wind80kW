"""A monochrome presentation layer; numeric inputs and source palettes stay intact.

Category timelines and simulation reports opt out of chart recoloring. CAD source materials and
photographs retain their source appearance; their surrounding UI is neutral.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from functools import wraps
from pathlib import Path
import re

ROOT=Path(__file__).parent
_PRESERVE_CHARTS=ContextVar('wind_preserve_chart_colors',default=False)


@contextmanager
def preserve_chart_colors():
    token=_PRESERVE_CHARTS.set(True)
    try:yield
    finally:_PRESERVE_CHARTS.reset(token)
HEX=re.compile(r'#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})(?![0-9a-fA-F])')
RGB=re.compile(r'rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(\s*,\s*[\d.]+)?\s*\)',re.I)
NAMES={'red':'#777777','green':'#666666','blue':'#555555','teal':'#666666','orange':'#888888','gold':'#999999','purple':'#555555','violet':'#aaaaaa','navy':'#333333','yellow':'#bdbdbd','cyan':'#aaaaaa','magenta':'#888888','brown':'#555555'}
NAMED=re.compile(r'(?<![\w-])('+ '|'.join(NAMES) +r')(?![\w-])',re.I)
COLOR_KEY=re.compile(r'(?:^|[._])(?:color|colors|colorscale|colorway|fillcolor|bgcolor|bordercolor|linecolor|paper_bgcolor|plot_bgcolor)$',re.I)


def _gray(r,g,b):
    return max(0,min(255,round(.2126*r+.7152*g+.0722*b)))


def neutral_colors(value):
    """Replace CSS color tokens, preserving URLs, transparency and non-color data."""
    if not isinstance(value,str):return value
    urls=[]
    def save_url(m):urls.append(m[0]);return '___MINIMAL_URL_'+str(len(urls)-1)+'___'
    text=re.sub(r'url\([^)]*\)',save_url,value,flags=re.I)
    def hex_color(m):
        token=m[1]
        if len(token) in (3,4):token=''.join(c*2 for c in token)
        gray=_gray(*(int(token[i:i+2],16) for i in (0,2,4)))
        return '#'+f'{gray:02x}'*3+token[6:]
    text=HEX.sub(hex_color,text)
    text=RGB.sub(lambda m:('rgba' if m[4] else 'rgb')+'('+', '.join([str(_gray(float(m[1]),float(m[2]),float(m[3])))]*3)+(m[4] or '')+')',text)
    text=NAMED.sub(lambda m:NAMES[m[0].lower()],text)
    for index,url in enumerate(urls):text=text.replace('___MINIMAL_URL_'+str(index)+'___',url)
    return text


def neutral_css(css):
    # Only declaration bodies: IDs and selectors such as #cad-analysis remain exact.
    return re.sub(r'\{([^{}]*)\}',lambda m:'{'+neutral_colors(m[1])+'}',css)


def neutral_plotly_node(value,key=''):
    """Copy Plotly display properties without editing values, labels, dates or IDs."""
    if key.lower().endswith('colorscale') and isinstance(value,str):
        return [[0,'#f0f0ee'],[.5,'#9a9a96'],[1,'#303234']]
    if COLOR_KEY.search(key):
        if hasattr(value,'tolist'):value=value.tolist()
        if isinstance(value,str):return neutral_colors(value)
        if isinstance(value,(list,tuple)):
            return [neutral_plotly_node(item,'color') for item in value]
    if isinstance(value,dict):return {k:neutral_plotly_node(v,k) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [neutral_plotly_node(v,key) for v in value]
    return value


def neutral_figure(figure):
    import plotly.graph_objects as go
    if hasattr(figure,'to_plotly_json'):return go.Figure(neutral_plotly_node(figure.to_plotly_json()))
    if isinstance(figure,(dict,list,tuple)):return go.Figure(neutral_plotly_node(figure))
    return figure


def minimal_html(document,*,preserve_charts=False):
    if not isinstance(document,str):return document
    if preserve_charts and '<html' in document.lower():
        document=re.sub(r'(<html\b)([^>]*>)',lambda m:m[0] if 'data-preserve-chart-colors' in m[2] else m[1]+' data-preserve-chart-colors'+m[2],document,count=1,flags=re.I)
    document=re.sub(r'(<style\b[^>]*>)(.*?)(</style>)',lambda m:m[0] if 'data-preserve-colors' in m[1] else m[1]+neutral_css(m[2])+m[3],document,flags=re.I|re.S)
    document=re.sub(r'(<[^>]+\bstyle\s*=\s*)([\'"])(.*?)\2',lambda m:m[0] if 'data-preserve-color' in m[1] else m[1]+m[2]+neutral_colors(m[3])+m[2],document,flags=re.I|re.S)
    if '<html' in document.lower():
        runtime=(ROOT/'assets/minimal_theme.js').read_text()
        script='<script data-minimal-theme-runtime>'+runtime+'</script>'
        marker=r'<script\b[^>]*\bdata-minimal-theme-runtime[^>]*>.*?</script>'
        if re.search(marker,document,re.I|re.S):
            document=re.sub(marker,lambda m:script,document,count=1,flags=re.I|re.S)
        else:document=re.sub(r'(<head\b[^>]*>)',lambda m:m[1]+script,document,count=1,flags=re.I)
    return document


def install_minimal_theme():
    """Install idempotent presentation adapters for the whole Streamlit app."""
    import streamlit as st
    import streamlit.components.v1 as components
    if not getattr(st,'_wind_minimal_theme_installed',False):
        originals={name:getattr(st,name) for name in ['html','markdown','plotly_chart']}
        @wraps(originals['html'])
        def show_html(body,*args,**kwargs):return originals['html'](minimal_html(body),*args,**kwargs)
        @wraps(originals['markdown'])
        def show_markdown(body,*args,**kwargs):
            if kwargs.get('unsafe_allow_html') or (args and args[0] is True):body=minimal_html(body)
            return originals['markdown'](body,*args,**kwargs)
        @wraps(originals['plotly_chart'])
        def show_chart(figure_or_data,*args,**kwargs):return originals['plotly_chart'](figure_or_data if _PRESERVE_CHARTS.get() else neutral_figure(figure_or_data),*args,**kwargs)
        st.html=show_html;st.markdown=show_markdown;st.plotly_chart=show_chart
        original_html=components.html
        @wraps(original_html)
        def iframe_html(html,*args,**kwargs):return original_html(minimal_html(html),*args,**kwargs)
        components.html=iframe_html
        declare=components.declare_component
        @wraps(declare)
        def declare_component(*args,**kwargs):
            component=declare(*args,**kwargs)
            @wraps(component)
            def render_component(*call_args,**call_kwargs):
                if isinstance(call_kwargs.get('html'),str):call_kwargs['html']=minimal_html(call_kwargs['html'])
                if isinstance(call_kwargs.get('css'),str):call_kwargs['css']=neutral_css(call_kwargs['css'])
                return component(*call_args,**call_kwargs)
            return render_component
        components.declare_component=declare_component
        # Rebuild component factories that may predate the presentation adapter.
        st.cache_resource.clear()
        st._wind_minimal_theme_installed=True
    # Styled dataframes use a copied presentation object; source cells/formatters remain intact.
    from pandas.io.formats.style import Styler
    for name in ('dataframe','table'):
        renderer=getattr(st,name)
        if getattr(renderer,'_wind_minimal_table',False):continue
        @wraps(renderer)
        def show_table(data=None,*args,_renderer=renderer,**kwargs):
            if isinstance(data,Styler):
                data=deepcopy(data).set_properties(**{'color':'#303234','background-color':'#fafaf9','border-color':'#dedfdb'})
            return _renderer(data,*args,**kwargs)
        show_table._wind_minimal_table=True
        setattr(st,name,show_table)
    st.html('<style>'+ (ROOT/'assets/minimal_native.css').read_text()+'</style>')
