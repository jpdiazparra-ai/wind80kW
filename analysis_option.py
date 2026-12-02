"""Alternative project analysis, using the published workbook's validation rules."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import html
import json
import unicodedata
from urllib.parse import urlsplit, urlunsplit
import re
import time
import textwrap

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
import streamlit.components.v1 as components
from timeline_scroll import timeline_document
from timeline_export import build_technical_timeline_pdf, technical_deviation_rows
from capital_detail import render_system_detail
from capital_risk_view import render_capital_risk
from capital_charts import render_capital_comparison, render_responsible_funds
from display_currency import amount, currency_code, currency_label, currency_number_format, currency_column_config, currency_export, convert_workbook, exchange_rate
from commercial_analysis import render_commercial_analysis
from valuation10_view import render_valuation10
from valuation80_view import render_valuation80

SOURCE = 'https://docs.google.com/spreadsheets/d/e/2PACX-1vQOSK1DE0sEuK5Cl-bIahOjtdP6qsBobzqSlekorQCY9gRpwhRDzHYxh9c-Q-mKoQ/pub'
SHEETS = {'Resumen': '1915913369', 'Plan': '1067836629', 'Costos': '1676526428', 'Revision': '570299566', 'Desembolsos': '552718655'}
MONTHS = {'ene':'01','feb':'02','mar':'03','abr':'04','may':'05','jun':'06','jul':'07','ago':'08','sept':'09','sep':'09','oct':'10','nov':'11','dic':'12'}
VIEWS = [
    ('capital', 'SUB BLOQUE 1', 'Estrategia de Capital y Costos', 'Dimensiona el presupuesto y la caja pendiente, programa los desembolsos y revisa el costo comercial por sistema y paquete.'),
    ('technical', 'SUB BLOQUE 2', 'Ejecución Técnica y Ruta de Hitos', 'Sigue el avance de ingeniería, los hitos y el cronograma; identifica desvíos, dependencias y evidencia de cierre.'),
    ('pmo', 'SUB BLOQUE 3', 'Gobernanza de Costos y Control PMO', 'Evalúa aprobaciones, conciliación y trazabilidad de los costos para priorizar las decisiones de control del proyecto.'),
    ('valuation', 'SUB BLOQUE 4', 'Caso de Inversión · 10 kW', 'Examina el caso exclusivo de 10 kW: valorización, inversión y socios, fabricación, operación y caja.'),
    ('valuation80', 'SUB BLOQUE 5', 'Caso de Inversión · 80 kW', 'Examina la rentabilidad del caso exclusivo de 80 kW, su inversión, fabricación, desarrollo industrial y necesidades de caja.'),
]


def number(value):
    if pd.isna(value):
        return np.nan
    if isinstance(value, (float, int, np.number)):
        return float(value)
    text = str(value).strip().replace('\u00a0', '').replace(' ', '').replace('$', '').replace('%', '')
    if text in ('', '—', '–', '-'):
        return np.nan
    negative = text.startswith('(') and text.endswith(')')
    text = text.strip('()').replace('.', '').replace(',', '.')
    try:
        result = float(text)
    except ValueError:
        return np.nan
    return -result if negative else result


def money(value):
    return 'Por validar' if pd.isna(value) else amount(value)


def dates(series):
    def translate(value):
        text = str(value).strip().lower()
        for month, replacement in MONTHS.items():
            text = re.sub(rf'(?<=-){month}(?=-)', replacement, text)
        return text
    return pd.to_datetime(series.map(translate), errors='coerce', format='mixed', dayfirst=True)


def table_from(raw, header, id_column):
    frame = raw.iloc[header + 1:].copy()
    frame.columns = raw.iloc[header].astype(str).str.strip()
    frame = frame.loc[:, frame.columns != ''].copy()
    if id_column not in frame:
        raise ValueError(f'Falta la columna {id_column} en la fuente publicada.')
    frame=frame[frame[id_column].astype(str).str.strip().ne('')].copy()
    frame.attrs['source_rows']=dict(zip(frame[id_column],frame.index+1))
    return frame.reset_index(drop=True)


def cash_from_costs(costs, plan):
    """The current workbook keeps one cash balance and FC date per Costos ID."""
    fields = ['Fecha FC / desembolso', 'Saldo pendiente caja CLP', 'Estado de pago caja',
        'Incluir en caja', 'Validación caja', 'Caja programada CLP', 'Caja por validar CLP']
    missing = [field for field in fields if field not in costs]
    if missing:
        raise ValueError('Faltan columnas de caja en Costos: ' + ', '.join(missing))
    include = costs['Incluir en caja'].str.strip().str.casefold().isin(['sí', 'si'])
    unpaid = costs['Estado de pago caja'].str.strip().str.casefold().isin(['no pagado', 'parcial'])
    # Costos may also publish descriptive columns. Keep the Plan descriptions
    # authoritative and avoid pandas renaming them with _x / _y suffixes.
    selected = costs[include & unpaid].drop(columns=['Proyecto', 'Actividad / entregable'], errors='ignore').merge(
        plan[['ID', 'Proyecto', 'Actividad / entregable']], on='ID', validate='one_to_one')
    cash = pd.DataFrame(index=selected.index)
    cash['ID actividad'] = selected['ID']
    cash['Proyecto'] = selected['Proyecto']
    cash['Concepto / cuota'] = selected['Actividad / entregable']
    cash['Capas del Archivo'] = selected.get('Capas del Archivo', pd.Series('', index=selected.index))
    cash['Paquete / línea'] = selected.get('Paquete / línea', pd.Series('', index=selected.index))
    cash['Fecha FC / desembolso'] = selected['Fecha FC / desembolso']
    cash['Saldo pendiente CLP'] = selected['Saldo pendiente caja CLP'].map(number)
    cash['Validación del saldo'] = selected['Validación caja']
    cash['Estado de pago'] = selected['Estado de pago caja']
    cash['Caja programada CLP'] = selected['Caja programada CLP'].map(number)
    cash['Caja calendarizada por validar CLP'] = selected['Caja por validar CLP'].map(number)
    validated = selected['Validación caja'].str.strip().str.casefold().eq('validado')
    cash['Caja calendarizada validada CLP'] = cash['Caja programada CLP'].where(validated)
    cash['Pendiente validado CLP'] = cash['Saldo pendiente CLP'].where(validated)
    cash['Referencia por validar CLP'] = cash['Saldo pendiente CLP'].where(~validated)
    cash['Respaldo / observaciones'] = selected['Sustento / observaciones']
    cash['Alerta caja'] = selected['Alerta caja']
    cash['Caja sin fecha CLP'] = selected['Caja sin fecha CLP'].map(number)
    cash['_date'] = dates(cash['Fecha FC / desembolso'])
    return cash.reset_index(drop=True)


def calendar_from_programmed_cash(costs):
    """Calendar authority: AP (programmed cash), filtered only by AM = Sí.

    AN labels the same AP amount as validated/pending; neither AQ nor the
    outstanding balance replaces or supplements AP, regardless of payment state.
    Values may already be converted at the display boundary.
    """
    required = ['ID', 'Incluir en caja', 'Caja programada CLP', 'Fecha FC / desembolso']
    missing = [field for field in required if field not in costs]
    if missing:
        raise ValueError('Faltan columnas para calendarizar AP con AM = Sí: '+', '.join(missing))
    include = costs['Incluir en caja'].fillna('').astype(str).str.strip().str.casefold().isin(['sí','si'])
    selected = costs.loc[include].copy()
    result = pd.DataFrame(index=selected.index)
    result['ID actividad'] = selected['ID']
    result['B · Hito objetivo'] = selected.get('_cost_hito_objetivo', selected.get('Hito objetivo', pd.Series('',index=selected.index)))
    result['AM · Incluir en caja'] = selected['Incluir en caja']
    result['Fila Costos'] = selected.get('_source_costs_row', pd.Series(np.nan,index=selected.index))
    if '_cost_calendar_ap_clp' in selected:
        result['AP · Caja programada CLP · origen'] = selected['_cost_calendar_ap_clp']
    fields = {'Proyecto':'Proyecto', 'Concepto / cuota':'Actividad / entregable',
        'Capas del Archivo':'Capas del Archivo', 'Paquete / línea':'Paquete / línea',
        'Fecha FC / desembolso':'Fecha FC / desembolso', 'Validación del saldo':'Validación caja',
        'Estado de pago':'Estado de pago caja', 'Respaldo / observaciones':'Sustento / observaciones', 'Alerta caja':'Alerta caja'}
    for target, field in fields.items():
        result[target] = selected.get(field, pd.Series('',index=selected.index))
    result['Saldo pendiente CLP'] = selected.get('Saldo pendiente caja CLP',pd.Series(np.nan,index=selected.index)).map(number)
    result['Caja programada CLP'] = selected['Caja programada CLP'].map(number)
    validated = result['Validación del saldo'].fillna('').astype(str).str.strip().str.casefold().eq('validado')
    result['Pendiente validado CLP'] = result['Caja programada CLP'].where(validated)
    result['Referencia por validar CLP'] = result['Caja programada CLP'].where(~validated)
    result['_date'] = dates(result['Fecha FC / desembolso'])
    result.attrs['calendar_basis'] = 'AP'
    return result.reset_index(drop=True)


def _sheet_name_key(name):
    text = unicodedata.normalize('NFKD', name.strip().casefold())
    return ''.join(char for char in text if not unicodedata.combining(char))


def published_sheet_ids(document):
    """Read published tab metadata without executing the page's JavaScript."""
    pattern = r'items\.push\(\{\s*name:\s*("(?:\\.|[^"\\])*")[^}]*?\bgid:\s*"(-?\d+)"'
    sheets = {}
    for match in re.finditer(pattern, document, re.S):
        # Google uses JS string literals: normalize hex escapes for JSON decoding.
        encoded = re.sub(r'\\x([0-9a-fA-F]{2})', lambda value: r'\u00'+value.group(1), match.group(1))
        name = json.loads(encoded)
        key = _sheet_name_key(name)
        if key in sheets and sheets[key] != match.group(2):
            raise ValueError('La publicación contiene pestañas ambiguas con el nombre '+name+'.')
        sheets[key] = match.group(2)
    return sheets


def resolve_published_sheets(source_url, sheets):
    """Resolve current gids by published names, never by tab position."""
    parsed = urlsplit(source_url)
    if parsed.hostname != 'docs.google.com' or not re.fullmatch(r'/spreadsheets/d/e/[^/]+/pub/?', parsed.path):
        return source_url, sheets
    path = parsed.path.rstrip('/')
    base_url = urlunsplit((parsed.scheme, parsed.netloc, path, '', ''))
    metadata_url = urlunsplit((parsed.scheme, parsed.netloc, path+'html', '', ''))
    response = requests.get(metadata_url, headers={'Cache-Control':'no-cache', 'Pragma':'no-cache'}, timeout=(10,40))
    response.raise_for_status()
    current = published_sheet_ids(response.text)
    missing = [name for name, _ in sheets if _sheet_name_key(name) not in current]
    if missing:
        raise ValueError('Faltan pestañas en el documento publicado: '+', '.join(missing)+'. Publica esas pestañas para cargar el análisis.')
    return base_url, tuple((name,current[_sheet_name_key(name)]) for name,_ in sheets)


@st.cache_data(ttl=45, show_spinner=False)
def load_workbook(refresh_nonce=0, source_url=SOURCE, sheets=tuple(SHEETS.items())):
    source_url, sheets = resolve_published_sheets(source_url, sheets)
    token = f'{refresh_nonce}_{time.time_ns()}'
    def download(item):
        name, gid = item
        response = requests.get(source_url, params={'output':'csv', 'gid':gid, '_cb':token},
            headers={'Cache-Control':'no-cache', 'Pragma':'no-cache'}, timeout=(10, 40))
        response.raise_for_status()
        return name, pd.read_csv(BytesIO(response.content), header=None, dtype=str, keep_default_na=False)
    with ThreadPoolExecutor(max_workers=5) as pool:
        raw = dict(pool.map(download, sheets))
    for attempt in range(3):
        plan = table_from(raw['Plan'], 4, 'ID')
        plan = plan.rename(columns={col: 'Criterio' for col in plan if col.casefold() == 'criterio'})
        # Plan can contain preallocated IDs for activities that have not been entered.
        # Ignore only rows empty in every field except ID; partially entered work
        # must still participate in validation against Costos.
        populated = plan.drop(columns='ID').apply(lambda col: col.fillna('').astype(str).str.strip().ne('')).any(axis=1)
        plan = plan.loc[populated].reset_index(drop=True)
        costs = table_from(raw['Costos'], 4, 'ID')
        if set(plan['ID']) == set(costs['ID']):
            break
        if attempt < 2:
            # Published tabs may briefly expose different revisions while edited.
            # Re-read both tabs together before declaring a genuine mismatch.
            time.sleep(0.3 * (attempt + 1))
            token = f'{refresh_nonce}_{time.time_ns()}'
            related = [(name, gid) for name, gid in sheets if name in ('Plan', 'Costos')]
            with ThreadPoolExecutor(max_workers=2) as pool:
                raw.update(pool.map(download, related))
    revision = table_from(raw['Revision'], 4, 'ID')
    for name, frame in [('Plan', plan), ('Costos', costs), ('Revision', revision)]:
        if frame['ID'].duplicated().any():
            raise ValueError(f'{name} contiene IDs duplicados; revisa la planilla antes de agregar montos.')
    missing_cost_ids = sorted(set(plan['ID']) - set(costs['ID']),
        key=lambda value: re.sub(r'\d+', lambda match: match.group().zfill(20), value))
    orphan_cost_ids = sorted(set(costs['ID']) - set(plan['ID']),
        key=lambda value: re.sub(r'\d+', lambda match: match.group().zfill(20), value))
    if orphan_cost_ids:
        # Never drop financial records through the Plan-owned join below.
        raise ValueError('Costos contiene actividades sin correspondencia en Plan. Faltan en Plan: '
            + ', '.join(orphan_cost_ids[:15]) + ('…' if len(orphan_cost_ids) > 15 else ''))
    cash = cash_from_costs(costs, plan)
    # Financial amounts and commercial eligibility are owned by Costos.
    plan = plan.drop(columns=['Presupuesto referencia', 'Presupuesto vigente', 'Comercial anterior', 'Costo para producto', 'Registros conciliados'], errors='ignore')
    shared = [c for c in costs if c in plan and c != 'ID']
    tasks = plan.merge(costs.drop(columns=shared), on='ID', how='left', validate='one_to_one')
    tasks['_cost_hito_objetivo'] = tasks['ID'].map(costs.set_index('ID')['Hito objetivo'])
    # Calendar fields always belong to Costos, even if Plan repeats their headers.
    indexed_costs = costs.set_index('ID')
    for field in ['Fecha FC / desembolso','Incluir en caja','Caja programada CLP','Validación caja','Saldo pendiente caja CLP','Estado de pago caja']:
        tasks[field] = tasks['ID'].map(indexed_costs[field])
    tasks['_cost_calendar_ap_clp'] = tasks['ID'].map(indexed_costs['Caja programada CLP']).map(number)
    tasks['_source_plan_row']=tasks['ID'].map(plan.attrs.get('source_rows',{}))
    tasks['_source_costs_row']=tasks['ID'].map(costs.attrs.get('source_rows',{}))
    tasks['_cost_record_missing'] = tasks['ID'].isin(missing_cost_ids)
    tasks = tasks.merge(revision[['ID', 'Estado / avance actual', 'Control de dependencia']], on='ID', how='left', validate='one_to_one')
    for col in ['Presupuesto referencia', 'Presupuesto vigente', 'Comercial anterior', 'AC económico', 'EAC económico', 'VAC al cierre', 'EV', 'PV', 'CPI', 'SPI', 'ETC actualizado']:
        tasks[col] = tasks[col].map(number)
    tasks['_progress'] = tasks['Avance físico'].map(number)
    for col in ['Inicio base', 'Fin base', 'Fin previsto actual', 'Fin real']:
        tasks[col] = dates(tasks[col])
    tasks['_delay'] = (tasks['Fin previsto actual'] - tasks['Fin base']).dt.days
    cutoff = dates(pd.Series([raw['Resumen'].iloc[3,1]])).iloc[0]
    if pd.isna(cutoff):
        raise ValueError('La fecha de corte del documento no es válida.')
    consulted_at = pd.Timestamp.now(tz='America/Santiago').strftime('%d-%m-%Y %H:%M:%S')
    tasks.attrs.update(document_cutoff=cutoff.strftime('%d-%m-%Y'), consulted_at=consulted_at,
        source_url=source_url, source_sheets=dict(sheets), missing_cost_ids=missing_cost_ids)
    return tasks, cash, cutoff, consulted_at


def render_cost_reconciliation_notice(tasks):
    """Keep technical work visible while its Costos records are being completed."""
    if '_cost_record_missing' not in tasks:
        return
    pending = tasks.loc[tasks['_cost_record_missing'].eq(True)]
    if pending.empty:
        return
    ids = ', '.join(pending['ID'].astype(str).iloc[:15]) + ('…' if len(pending) > 15 else '')
    st.warning(f'{len(pending)} actividades de Plan aún no tienen registro en Costos: {ids}. '
        'Se conservan en el cronograma con importes sin informar. Los totales monetarios '
        'y la caja solo incluyen registros existentes de Costos; la valorización de estas actividades está pendiente.')
    with st.expander('Actividades pendientes de vincular en Costos'):
        fields = ['ID', 'Proyecto', 'Hito objetivo', 'Sistema', 'Paquete / línea',
                  'Actividad / entregable', 'Responsable persona']
        st.dataframe(pending.reindex(columns=fields), hide_index=True, use_container_width=True)
        st.caption('Completa los registros en la hoja Costos usando los mismos IDs de Plan '
            'y luego pulsa Actualizar todo. Un importe sin informar no equivale a cero.')


def weighted_progress(frame):
    known = frame['_progress'].notna() & frame['Presupuesto referencia'].notna() & frame['Presupuesto referencia'].gt(0)
    scope = frame[known]
    total = scope['Presupuesto referencia'].sum()
    return float((scope['_progress'] * scope['Presupuesto referencia']).sum() / total) if total > 0 else np.nan


def metrics(items):
    body = ''.join(f'<article class="option-kpi"><span>{html.escape(label)}</span><strong>{html.escape(str(value))}</strong><small>{html.escape(note)}</small></article>' for label, value, note in items)
    st.html(f'<div class="option-kpis">{body}</div>')


def chart(fig, key):
    fig.update_layout(font=dict(family='Arial, sans-serif', size=12, color='#475569'), paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='#FFFFFF', margin=dict(l=16,r=25,t=40,b=40), legend_title_text=None)
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True, gridcolor='#EDF2F6')
    st.plotly_chart(fig, use_container_width=True, config={'displaylogo':False}, key=f'option4_{key}')


def filters(tasks, view):
    with st.container(border=True, key=f'option4_filters_{view}'):
        if view == 'capital':
            st.html('<div class="option-filter-head"><span class="option-filter-icon" aria-hidden="true">'
                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4h18l-7 8v7l-4 2v-9z"/></svg></span>'
                '<div><span class="option-filter-eyebrow">ALCANCE DEL ANÁLISIS</span><strong>Selecciona el capital que quieres revisar</strong>'
                '</div></div>')
        else:
            st.markdown('**Filtros de análisis**')
        scope = tasks.copy()
        cols = st.columns(4)
        for area, field in zip(cols, ['Proyecto','Hito objetivo','Sistema','Estado por avance']):
            key=f'option4_{view}_{field}'
            options=sorted(scope[field].dropna().astype(str).loc[lambda x:x.ne('')].unique())
            if key in st.session_state:
                st.session_state[key]=[v for v in st.session_state[key] if v in options]
            with area:
                selected=st.multiselect(field, options, key=key, placeholder={'Proyecto':'Todos los proyectos','Hito objetivo':'Todos los hitos','Sistema':'Todos los sistemas','Estado por avance':'Todos los estados'}[field])
            if selected:
                scope=scope[scope[field].isin(selected)].copy()
        if view == 'capital':
            st.html(f'<div class="option-filter-footer"><span><b>{len(scope)}</b> de {len(tasks)} actividades en alcance</span>'
                '<span>Los gráficos, la caja y los responsables siguen esta selección.</span></div>')
        else:
            st.caption(f'{len(scope)} de {len(tasks)} actividades · Todos los indicadores de esta vista respetan la selección.')
    return scope


def capital_dimension_summary(tasks, cash, dimension):
    """Aggregate budgets once per activity and cash once per disbursement."""
    rows = []
    for name, group in tasks.groupby(dimension, dropna=False):
        quotas = cash[cash['ID actividad'].isin(group['ID'])]
        rows.append({
            dimension: name if pd.notna(name) and str(name).strip() else 'Sin clasificar',
            'Actividades': len(group),
            'Presupuesto referencia': group['Presupuesto referencia'].sum(min_count=1),
            'Caja por validar': quotas['Referencia por validar CLP'].sum(min_count=1),
            'Caja validada': quotas['Pendiente validado CLP'].sum(min_count=1),
            'Actividades de caja': len(quotas),
            'Avance físico %': weighted_progress(group),
        })
    summary = pd.DataFrame(rows).sort_values('Presupuesto referencia', ascending=False, na_position='last')
    total = summary['Presupuesto referencia'].sum(min_count=1)
    summary['Participación %'] = summary['Presupuesto referencia'] / total * 100 if pd.notna(total) and total > 0 else np.nan
    return summary


CAPITAL_TURBINES = ['Ambas turbinas', '10 kW', '80 kW']


def capital_turbine_labels(tasks):
    """Classify the Plan project without confusing 10/80 kW with 100/800 kW."""
    projects=tasks['Proyecto'].fillna('').astype(str)
    labels=pd.Series('Otros proyectos',index=tasks.index,dtype=object)
    for capacity in (10,80):
        selected=projects.str.contains(rf'(?<![\d.,]){capacity}\s*kw\b',case=False,regex=True)
        labels.loc[selected]=f'{capacity} kW'
    return labels


def capital_turbine_scope(tasks, selection):
    if selection == 'Ambas turbinas':return tasks.copy()
    return tasks.loc[capital_turbine_labels(tasks).eq(selection)].copy()


def calendar_turbine_scope(tasks, selection):
    """Scope AP by Costos column B, retaining Plan projects for technical views."""
    if selection == 'Ambas turbinas':
        return tasks.copy()
    field = '_cost_hito_objetivo' if '_cost_hito_objetivo' in tasks else 'Hito objetivo' if 'Hito objetivo' in tasks else None
    if field is None:
        return capital_turbine_scope(tasks, selection)
    capacity = 80 if selection == '80 kW' else 10
    matches = tasks[field].fillna('').astype(str).str.contains(
        rf'(?<![\d.,]){capacity}\s*k\s*w\b', case=False, regex=True)
    return tasks.loc[matches].copy()


def capital_comparison_summary(tasks, cash, dimension, selection):
    """In the joint view retain each turbine's systems and milestones separately."""
    grouped=tasks.copy()
    if selection=='Ambas turbinas' and dimension!='Proyecto':
        turbine=capital_turbine_labels(grouped)
        labels=grouped[dimension].fillna('').astype(str).str.strip().replace('','Sin clasificar')
        grouped[dimension]=labels+' · '+turbine
    summary=capital_dimension_summary(grouped,cash,dimension)
    summary['Caja pendiente de cubrir']=summary[['Caja validada','Caja por validar']].sum(axis=1,min_count=1)
    total=summary['Caja pendiente de cubrir'].sum(min_count=1)
    summary['Participación %']=summary['Caja pendiente de cubrir']/total*100 if pd.notna(total) and total>0 else np.nan
    return summary.sort_values('Caja pendiente de cubrir',ascending=False,na_position='last').reset_index(drop=True)


def render_capital_dimensions(tasks, cash):
    with st.container(border=True, key='option4_analysis_budget'):
        st.subheader('Caja pendiente de cubrir')
        st.caption('Saldos pendientes de pago incluidos en caja: validada + por validar. Los gráficos y el detalle usan los mismos registros de Costos, agrupados por proyecto, hito o sistema.')
        selection=st.selectbox('Turbina para comparar',CAPITAL_TURBINES,key='option4_capital_comparison_turbine',
            help='Aplica a los gráficos, totales, detalles y descargas de este panel. Respeta los filtros superiores.')
        tasks=capital_turbine_scope(tasks,selection)
        if tasks.empty:
            st.info('No hay actividades de '+selection+' con los filtros actuales. Ajusta la turbina o los filtros superiores.')
            return
        st.caption('Vista: '+selection+'. En la vista conjunta, cada sistema e hito identifica su turbina. Los filtros superiores siguen vigentes.')
        tabs = st.tabs(['Por proyecto', 'Por hito', 'Por sistema'])
        for tab, dimension, key in zip(tabs, ['Proyecto', 'Hito objetivo', 'Sistema'], ['project', 'milestone', 'system']):
            with tab:
                summary = capital_comparison_summary(tasks, cash, dimension, selection)
                chart_categories=tasks[dimension].fillna('').astype(str).str.strip().replace('','Sin clasificar')
                if selection=='Ambas turbinas' and dimension!='Proyecto':
                    chart_categories=chart_categories+' · '+capital_turbine_labels(tasks)
                render_capital_comparison(summary, dimension, key, tasks=tasks, cash=cash, categories=chart_categories)
                # Reads come from the same aggregates as the charts, respecting all filters.
                known = summary[summary['Caja pendiente de cubrir'].notna()]
                if not known.empty:
                    lead = known.iloc[0]
                    share = lead['Participación %']
                    share_text = f' ({share:.1f}% de la caja pendiente seleccionada)' if pd.notna(share) else ''
                    top = html.escape(str(lead[dimension]))
                    pending = summary['Caja por validar'].sum(min_count=1)
                    valid = summary['Caja validada'].sum(min_count=1)
                    validation_text = 'No hay caja validada informada.' if pd.isna(valid) else f'Caja validada informada: {money(valid)}.'
                    st.html('<div class="option-capital-reading"><span>LECTURA DE CAPITAL</span>'
                        f'<p><b>{top}</b> concentra la mayor caja pendiente: <b>{money(lead["Caja pendiente de cubrir"])}</b>{share_text}.</p>'
                        f'<p>Caja por validar de la selección: <b>{money(pending)}</b>. {validation_text}</p></div>')
                with st.expander(f'Detalle de capital por {dimension.lower()}',expanded=dimension=='Sistema'):
                    if dimension=='Sistema':
                        categories=tasks['Sistema'].fillna('').astype(str).str.strip().replace('','Sin clasificar')
                        if selection=='Ambas turbinas':categories=categories+' · '+capital_turbine_labels(tasks)
                        render_system_detail(summary,tasks,cash,categories,SOURCE,SHEETS,selection)
                    else:
                        st.dataframe(summary, hide_index=True, use_container_width=True,
                            column_config={
                                field: st.column_config.NumberColumn(field + ' ('+currency_code()+')', format=currency_number_format())
                                for field in ['Presupuesto referencia', 'Caja pendiente de cubrir', 'Caja por validar', 'Caja validada']
                            })
                    st.download_button('Descargar este análisis', currency_export(summary).to_csv(index=False).encode('utf-8-sig'),
                        file_name=f'capital_por_{key}_{selection.replace(" ","_")}.csv', mime='text/csv', key=f'option4_capital_{key}_download')


def capital_view(tasks, cash, cutoff):
    render_milestone_overview(tasks, cash=cash)
    if tasks.empty:
        st.info('No hay actividades para la selección.')
        return
    selected=cash[cash['ID actividad'].isin(tasks['ID'])].copy()
    render_capital_dimensions(tasks, selected)
    render_commercial_analysis(tasks)
    render_responsible_funds(tasks, selected, capital_dimension_summary)


def render_disbursement_calendar(refresh_nonce=0):
    from capital_calendar_view import render_direct_calendar
    return render_direct_calendar(refresh_nonce)



def cash_reconciliation_data(tasks,cash):
    required={'Estado de pago caja','Incluir en caja','Presupuesto vigente','Saldo pendiente caja CLP','Pagos registrados al corte'}
    if not required.issubset(tasks.columns):return None
    unpaid=tasks.loc[tasks['Estado de pago caja'].fillna('').str.strip().str.casefold().isin(['no pagado','parcial'])]
    included=unpaid['Incluir en caja'].fillna('').str.strip().str.casefold().isin(['sí','si'])
    def total(frame,field):return frame[field].map(number).sum(min_count=1)
    budget=total(unpaid,'Presupuesto vigente')
    paid=total(unpaid,'Pagos registrados al corte')
    balance=total(unpaid,'Saldo pendiente caja CLP')
    excluded=total(unpaid.loc[~included],'Saldo pendiente caja CLP')
    selected=total(cash,'Saldo pendiente CLP')
    programmed=total(cash,'Caja programada CLP')
    return pd.DataFrame([
        ('Presupuesto vigente · No pagado y Parcial',budget),
        ('Pagos ya registrados en esas partidas',paid),
        ('Saldo pendiente · antes de inclusión',balance),
        ('Saldo sin inclusión activa en caja',excluded),
        ('Saldo pendiente incluido · tarjetas y sistemas',selected),
        ('Caja programada publicada',programmed),
        ('Saldo incluido fuera de programación',selected-programmed),
    ],columns=['Concepto','Monto'])


def render_cash_reconciliation(tasks,cash):
    reconciliation=cash_reconciliation_data(tasks,cash)
    if reconciliation is None:return
    with st.expander('Conciliación · no pagados, saldo pendiente y caja programada'):
        display=reconciliation.copy()
        display['Monto · '+currency_code()]=display.pop('Monto').map(amount)
        st.dataframe(display,hide_index=True,use_container_width=True)
        st.caption('No pagado y Parcial son estados distintos. Sumar el presupuesto vigente de ambos incluye montos ya abonados. El saldo pendiente descuenta esos pagos; Incluir en caja determina el alcance del calendario.')
        blocked=cash.copy()
        blocked['Saldo fuera de programación']=blocked['Saldo pendiente CLP']-blocked['Caja programada CLP'].fillna(0)
        blocked=blocked.loc[blocked['Saldo fuera de programación'].gt(.001)]
        if not blocked.empty:
            st.caption(str(len(blocked))+' registros tienen saldo pendiente que la fuente no programa por completo. Las alertas publicadas se conservan para revisión.')
            fields=['ID actividad','Proyecto','Saldo pendiente CLP','Caja programada CLP','Saldo fuera de programación','Alerta caja','Fecha FC / desembolso']
            shown=blocked.reindex(columns=fields)
            st.dataframe(shown.style.format({field:amount for field in ['Saldo pendiente CLP','Caja programada CLP','Saldo fuera de programación']},na_rep='Sin informar'),hide_index=True,use_container_width=True)
            st.download_button('Descargar saldos fuera de programación',currency_export(shown).to_csv(index=False).encode('utf-8-sig'),file_name='saldos_fuera_programacion.csv',mime='text/csv',key='option4_cash_reconciliation_csv')


def build_timeline_rows(tasks, end, level):
    """Create one lane per hierarchy node, preserving distinct package parents."""
    scope = tasks.dropna(subset=['Inicio base', end]).copy()
    scope = scope[scope[end].ge(scope['Inicio base'])]
    for field in ['Sistema', 'Paquete / línea']:
        scope[field] = scope[field].fillna('').astype(str).str.strip().replace('', 'Sin clasificar')
    if level == 'Actividades':
        scope = scope.sort_values(['Sistema', 'Paquete / línea', 'Inicio base', end, 'ID'])
        scope['_lane'] = scope['ID']
        scope['_label'] = scope['ID'] + ' · ' + scope['Actividad / entregable']
        scope['_start'] = scope['Inicio base']
        scope['_end'] = scope[end]
        scope['_state'] = scope['Estado por avance']
        scope['_base_end'] = scope['Fin base']
        return scope
    fields = ['Sistema'] if level == 'Sistemas' else ['Sistema', 'Paquete / línea']
    rows = []
    for keys, group in scope.groupby(fields, sort=True):
        keys = keys if isinstance(keys, tuple) else (keys,)
        progress = weighted_progress(group)
        row = {field: value for field, value in zip(fields, keys)}
        row.update({
            '_lane': str(len(rows)), '_label': ' › '.join(keys),
            '_start': group['Inicio base'].min(), '_end': group[end].max(),
            '_base_end': group['Fin base'].max(), '_progress': progress,
            'Actividades': len(group), 'Avance físico %': progress,
            'Terminadas': int(group['_progress'].ge(100).sum()),
            '_state': 'Sin avance' if pd.isna(progress) else 'Completado' if progress >= 100 else 'En curso' if progress > 0 else 'Pendiente',
        })
        rows.append(row)
    return pd.DataFrame(rows)


def _timeline_select(label, options, key, **kwargs):
    if st.session_state.get(key) not in options:
        st.session_state[key] = options[0]
    return st.selectbox(label, options, key=key, **kwargs)


def timeline_tooltip(row, level, mode):
    """Keep hover cards bounded even for long task names or unbroken text."""
    def wrapped(value, lines=2):
        chunks = textwrap.wrap(' '.join(str(value).split()), width=42, break_long_words=True, break_on_hyphens=False)
        if len(chunks) > lines:
            chunks = chunks[:lines]
            chunks[-1] = chunks[-1][:41].rstrip() + '…'
        return '<br>'.join(html.escape(chunk) for chunk in chunks)

    def field(label, value):
        return f'{label}: {wrapped(value)}'

    progress = row.get('_progress')
    progress_label = 'Sin informar' if pd.isna(progress) else f'{progress:.1f}%'.replace('.', ',')
    title = wrapped(row['_label'], lines=3)
    items = [f'<b>{title}</b>', '']
    if level == 'Actividades':
        items += [field('Sistema', row['Sistema']), field('Paquete', row['Paquete / línea'])]
    items += [field('Estado', row['_state']), f'Avance físico: <b>{progress_label}</b>']
    if level != 'Actividades':
        items += [f'Actividades: {int(row["Actividades"])} · Terminadas: {int(row["Terminadas"])}']
    finish_label = 'Fin previsto' if mode == 'Previsión actual' else 'Fin base'
    items += [f'Inicio: {row["_start"]:%d-%m-%Y}', f'{finish_label}: {row["_end"]:%d-%m-%Y}']
    return '<br>'.join(items)


def render_technical_timeline(tasks):
    with st.container(key='option4_timeline_panel'):
        st.subheader('Cronograma técnico')
        st.caption('Sigue las fechas y el avance de las actividades que componen cada hito. Explora por sistema y paquete, filtra por estado y compara la previsión actual con la línea base para localizar cambios en el cronograma.')
        with st.container(border=True, key='option4_timeline_controls'):
            hito_key = 'option4_timeline_hitos'
            state_key = 'option4_timeline_states'
            level_key = 'option4_timeline_level'
            hito_options = sorted(tasks['Hito objetivo'].dropna().loc[lambda value: value.ne('')].unique())
            default_hitos = [value for value in hito_options if re.sub(r'[^a-z0-9]', '', value.casefold()) == 'premontaje10kw']
            if not st.session_state.get('option4_timeline_compact_defaults_v1'):
                st.session_state[hito_key] = default_hitos
                st.session_state[state_key] = ['En curso', 'Pendiente']
                st.session_state[level_key] = 'Actividades'
                st.session_state['option4_timeline_compact_defaults_v1'] = True
            st.session_state.setdefault(hito_key, default_hitos)
            st.session_state.setdefault(state_key, ['En curso', 'Pendiente'])
            st.session_state.setdefault(level_key, 'Actividades')
            st.session_state[hito_key] = [value for value in st.session_state[hito_key] if value in hito_options]
            hito_col, state_col = st.columns(2)
            with hito_col:
                selected_hitos = st.multiselect('Hito objetivo del cronograma', hito_options, key=hito_key,
                    placeholder='Todos los hitos', help='Selecciona uno o varios hitos. Sistemas y paquetes se ajustan a esta selección.')
            with state_col:
                selected_states = st.multiselect('Estado de las actividades del cronograma', ['Completado', 'En curso', 'Pendiente'], key=state_key,
                    placeholder='Selecciona uno o varios estados', help='Filtra las actividades antes de resumir sistemas o paquetes. Estos controles afectan al cronograma, su detalle y el ranking de desvíos.')
            hito_scope = tasks[tasks['Hito objetivo'].isin(selected_hitos)].copy() if selected_hitos else tasks.copy()
            system_col, package_col = st.columns(2)
            with system_col:
                systems = sorted(hito_scope['Sistema'].dropna().loc[lambda x: x.ne('')].unique())
                system = _timeline_select('Sistema del cronograma', ['Todos los sistemas', *systems], 'option4_timeline_system')
            scope = hito_scope[hito_scope['Sistema'].eq(system)].copy() if system != 'Todos los sistemas' else hito_scope.copy()
            with package_col:
                packages = sorted(scope['Paquete / línea'].dropna().loc[lambda x: x.ne('')].unique())
                package = _timeline_select('Paquete / línea del cronograma', ['Todos los paquetes', *packages], 'option4_timeline_package')
            if package != 'Todos los paquetes':
                scope = scope[scope['Paquete / línea'].eq(package)].copy()
            scope = scope[scope['Estado por avance'].isin(selected_states)].copy()
            level_col, date_col, compare_col = st.columns([1.4, 1.1, 1])
            with level_col:
                level = st.radio('Nivel de detalle', ['Sistemas', 'Paquetes / líneas', 'Actividades'], horizontal=True, key=level_key)
            with date_col:
                if not st.session_state.get('option4_forecast_finish_default_v1'):
                    st.session_state['option4_dates'] = 'Previsión actual'
                    st.session_state['option4_forecast_finish_default_v1'] = True
                mode = st.radio('Fechas del cronograma', ['Previsión actual', 'Base'], horizontal=True, key='option4_dates',
                    help='La previsión actual termina cada barra en Fin previsto actual. Base permite comparar con Fin base.')
            with compare_col:
                st.markdown('<div class="option-timeline-compare-label">Referencia de fechas</div>', unsafe_allow_html=True)
                compare_base = st.checkbox('Comparar con línea base', value=True, disabled=mode == 'Base', key='option4_timeline_baseline')
            activity_col, order_col = st.columns(2)
            with activity_col:
                if level == 'Actividades':
                    ids = scope.sort_values(['Inicio base', 'Fin base', 'ID'])['ID'].tolist()
                    if 'option4_timeline_ids' in st.session_state:
                        st.session_state['option4_timeline_ids'] = [value for value in st.session_state['option4_timeline_ids'] if value in ids]
                    names = scope.set_index('ID')['Actividad / entregable'].to_dict()
                    chosen = st.multiselect('Actividades del cronograma', ids, key='option4_timeline_ids', format_func=lambda value: f'{value} · {names.get(value, value)}', placeholder='Todas las actividades de la selección')
                    if chosen:
                        scope = scope[scope['ID'].isin(chosen)].copy()
            with order_col:
                if not st.session_state.get('option4_timeline_chronological_default_v1'):
                    st.session_state['option4_timeline_sort'] = 'Fecha de inicio'
                    st.session_state['option4_timeline_chronological_default_v1'] = True
                order = st.selectbox('Orden de lectura', ['Fecha de inicio', 'Fecha de término', 'Sistema y paquete'], key='option4_timeline_sort')
            end = 'Fin base' if mode == 'Base' else 'Fin previsto actual'
            rows = build_timeline_rows(scope, end, level)
            if rows.empty:
                st.info('No hay actividades con los estados y fechas seleccionados. Ajusta los filtros del cronograma.')
                return scope
            if order != 'Sistema y paquete':
                rows = rows.sort_values(['_start', '_end', '_label'] if order == 'Fecha de inicio' else ['_end', '_start', '_label'], kind='stable')

        scheduled_count = len(rows) if level == 'Actividades' else int(rows['Actividades'].sum())
        shown = rows.copy()
        overview_progress = weighted_progress(scope)
        progress_label = 'Sin referencia' if pd.isna(overview_progress) else f'{overview_progress:.1f}%'.replace('.', ',')
        state_colors = {'Completado':'#15803D', 'En curso':'#D97706', 'Pendiente':'#64748B'}
        badges = ''.join(
            f'<span class="option-state-badge"><i style="background:{color}"></i>{name}<b>{int(scope["Estado por avance"].eq(name).sum())}</b></span>'
            for name, color in state_colors.items()
        )
        hito_label = ' + '.join(selected_hitos) if selected_hitos else 'Todos los hitos'
        st.html(
            '<div class="option-timeline-context"><div><span class="option-timeline-eyebrow">RUTA DE EJECUCIÓN</span><strong>'
            + html.escape(hito_label + ' → ' + system + ' → ' + package) + '</strong>'
            f'<span>{level} · {mode} · {len(rows)} filas · cronograma completo</span></div>'
            f'<div class="option-state-legend">{badges}</div></div>'
            '<div class="option-timeline-summary">'
            f'<div><span>Actividades seleccionadas</span><b>{len(scope)}</b></div>'
            f'<div><span>Avance físico ponderado</span><b>{progress_label}</b></div>'
            f'<div><span>Con atraso previsto</span><b>{int(scope["_delay"].gt(0).sum())}</b></div>'
            f'<div><span>Actividades con fechas</span><b>{scheduled_count} / {len(scope)}</b></div></div>'
        )
        detail = scope.copy()
        columns = ['Hito objetivo', 'Sistema', 'Paquete / línea', 'ID', 'Actividad / entregable', 'Estado por avance', '_delay', 'Presupuesto vigente', '_progress', 'Inicio base', 'Fin base', 'Fin previsto actual']
        detail_order = ['Inicio base', end, 'ID'] if order == 'Fecha de inicio' else [end, 'Inicio base', 'ID'] if order == 'Fecha de término' else ['Sistema', 'Paquete / línea', 'Inicio base', 'ID']
        detail = detail[columns].sort_values(list(dict.fromkeys(detail_order)), kind='stable')
        shown['_tooltip'] = shown.apply(lambda row: timeline_tooltip(row, level, mode), axis=1)
        document, panel_height = timeline_document(shown, level, mode, compare_base)
        components.html(document, height=panel_height, scrolling=False)
        if scheduled_count < len(scope):
            st.caption(f'{len(scope) - scheduled_count} actividades no se dibujan por fechas incompletas o un fin anterior al inicio. Puedes revisarlas en el detalle de fechas.')
        selections = {
            'Hitos': ', '.join(selected_hitos) or 'Todos los hitos',
            'Estados': ', '.join(selected_states),
            'Sistema': system,
            'Paquete / línea': package,
            'Detalle y fechas': f'{level} · {mode} · Orden: {order}',
            'Comparación con línea base': 'Sí' if mode == 'Previsión actual' and compare_base else 'No',
        }
        if level == 'Actividades':
            selections['Actividades'] = ', '.join(chosen) if chosen else 'Todas las actividades de la selección'
        st.download_button(
            'Descargar cronograma · PDF',
            data=build_technical_timeline_pdf(shown, level, mode, compare_base, selections,
                                              selected_count=len(scope), milestone_tasks=scope,
                                              detail=detail, detail_currency=currency_code(), deviation_tasks=scope),
            file_name='cronograma_tecnico_seleccion_actual.pdf',
            mime='application/pdf', key='option4_timeline_pdf', on_click='ignore',
            help='Descarga el resumen, el detalle, el Gantt y el ranking de desvíos al final, con los filtros actuales.',
        )
    with st.container(key='option4_timeline_detail'):
        render_technical_detail_table(detail)
        st.download_button('Descargar detalle · CSV', data=currency_export(detail.rename(columns={'_progress':'Avance físico %','_delay':'Desvío previsto (días)'})).to_csv(index=False).encode('utf-8-sig'),
            file_name='cronograma_tecnico_filtrado.csv', mime='text/csv', key='option4_timeline_download')

    return scope


def explicit_milestone_rows(tasks):
    # Only the explicit Hito markers in Plan define the overview cards.
    packages = tasks['Paquete / línea'].fillna('').astype(str)
    return tasks[packages.str.contains(r'\bhitos?\b', case=False, regex=True, na=False)].copy()


def render_milestone_overview(tasks, cash=None):
    milestone_rows = explicit_milestone_rows(tasks)
    if milestone_rows.empty:
        st.info('No hay filas con Hito en Paquete / línea para construir las tarjetas.')
        return
    sequence = ['Premontaje 10 kW', 'Montaje 10 kW', 'Producto 10 kW', 'Piloto 80 kW', 'Producto 80 kW']
    available = milestone_rows['Hito objetivo'].dropna().unique().tolist()
    ordered = [name for name in sequence if name in available] + sorted(name for name in available if name not in sequence)
    cards = []
    finish_sources = []
    for index, name in enumerate(ordered, start=1):
        group = tasks[tasks['Hito objetivo'].eq(name)]
        markers = milestone_rows[milestone_rows['Hito objetivo'].eq(name)]
        display_name = ' / '.join(markers['Paquete / línea'].astype(str).str.strip().drop_duplicates())
        progress = weighted_progress(group)
        progress_label = 'Sin avance informado' if pd.isna(progress) else f'{progress:.1f}%'.replace('.', ',')
        percentage = 0 if pd.isna(progress) else float(np.clip(progress, 0, 100))
        completed = int(group['_progress'].ge(100).sum())
        delayed = int(group['_delay'].gt(0).sum())
        finish = markers['Fin previsto actual'].max()
        finish_label = 'Sin fecha' if pd.isna(finish) else finish.strftime('%d-%m-%Y')
        drivers = markers[markers['Fin previsto actual'].eq(finish)] if pd.notna(finish) else markers.iloc[:0]
        driver_ids = drivers['ID'].astype(str).tolist()
        source_label = 'Plan · ' + ', '.join(driver_ids[:2]) if driver_ids else 'Sin fecha informada en Plan'
        if len(driver_ids) > 2:
            source_label += f' + {len(driver_ids) - 2} actividades'
        finish_sources.extend(drivers[['Hito objetivo', 'Paquete / línea', 'ID', 'Actividad / entregable', 'Fin previsto actual']].to_dict('records'))
        tag = '80 kW' if '80' in name else '10 kW' if '10' in name else 'Hito'
        capital_html = ''
        if cash is not None:
            quotas = cash[cash['ID actividad'].isin(group['ID'])]
            reference = group['Presupuesto referencia'].sum(min_count=1)
            pending = quotas['Referencia por validar CLP'].sum(min_count=1)
            valid = quotas['Pendiente validado CLP'].sum(min_count=1)
            capital_html = (
                f'<div class="option-milestone-capital"><span>Presupuesto de referencia</span><strong>{money(reference)}</strong></div>'
                f'<div class="option-milestone-cash"><span>Caja por validar<b>{money(pending)}</b></span>'
                f'<span>Caja validada<b>{money(valid)}</b></span></div>'
            )
        cards.append(
            '<article class="option-milestone-card">'
            f'<div class="option-milestone-top"><span>HITO {index:02d}</span><i>{tag}</i></div>'
            f'<h3>{html.escape(display_name)}</h3>'
            f'{capital_html}'
            f'<div class="option-milestone-progress"><strong>{progress_label}</strong><span>avance físico</span></div>'
            f'<div class="option-milestone-track" role="img" aria-label="Avance: {progress_label}"><i style="width:{percentage:.2f}%"></i></div>'
            f'<div class="option-milestone-stats"><span><b>{completed} / {len(group)}</b> terminadas</span>'
            f'<span class="{"has-delay" if delayed else ""}"><b>{delayed}</b> con atraso previsto</span></div>'
            f'<div class="option-milestone-finish" title="{html.escape(source_label, quote=True)}"><span>Fin previsto actual</span><b>{finish_label}</b></div>'
            '</article>'
        )
    grid_class = 'option-milestone-grid option-capital-milestones' if cash is not None else 'option-milestone-grid option-technical-milestones'
    st.html(f'<div class="{grid_class}">' + ''.join(cards) + '</div>')
    with st.expander('Criterios y fuentes de los hitos'):
        st.caption('Nombre y fin previsto: marcadores Hito de Plan. El avance ponderado y los conteos resumen las actividades asignadas a cada hito.')
        st.caption('Solo se consideran los marcadores Hito de Paquete / línea. Si hay varios para el mismo Hito objetivo, la fecha corresponde al último de esos marcadores.')
        if finish_sources:
            st.dataframe(pd.DataFrame(finish_sources), hide_index=True, use_container_width=True,
                column_config={'Actividad / entregable':st.column_config.TextColumn(width='large'),
                    'Fin previsto actual':st.column_config.DatetimeColumn(format='DD-MM-YYYY')})
        else:
            st.info('No hay fechas previstas informadas para los hitos.')


def _technical_table_styles():
    return '''<style>
    .option-deviation{border:1px solid #DCE5ED;border-radius:16px;overflow:hidden;background:#FFF;color:#243B50;font-family:inherit;}
    .option-deviation *{box-sizing:border-box;}
    .option-deviation .deviation-head{display:flex;justify-content:space-between;align-items:center;gap:20px;padding:20px 24px;background:linear-gradient(115deg,#102A3B,#1D4858);color:#FFF;flex-wrap:wrap;}
    .option-deviation .deviation-eyebrow{display:block;color:#A6D8D2;font-size:10px;font-weight:700;letter-spacing:1.3px;margin-bottom:6px;}
    .option-deviation .deviation-title{font-size:19px;font-weight:700;line-height:1.3;}
    .option-deviation .deviation-summary{display:flex;gap:24px;flex-wrap:wrap;}
    .option-deviation .deviation-summary div{display:flex;flex-direction:column;gap:4px;}
    .option-deviation .deviation-summary b{font-size:22px;line-height:1.1;}
    .option-deviation .deviation-summary span{font-size:10px;color:#D0E3EA;}
    .option-deviation .deviation-scroll{max-height:560px;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:#9AAFBF #EDF2F6;}
    .option-deviation .deviation-scroll:focus-visible{outline:2px solid #0F766E;outline-offset:-2px;}
    .option-deviation table{width:100%;min-width:1240px;table-layout:fixed;border-collapse:separate;border-spacing:0;font-size:12px;line-height:1.55;}
    .option-deviation th{position:sticky;top:0;z-index:4;background:#EAF1F5;color:#486174;text-align:left;font-size:10px;font-weight:700;padding:14px 12px;white-space:normal;overflow-wrap:anywhere;border-bottom:1px solid #DCE5ED;}
    .option-deviation td{padding:17px 12px;vertical-align:top;border-bottom:1px solid #E7EDF2;white-space:normal;overflow-wrap:anywhere;word-break:normal;}
    .option-deviation tbody tr{--row-background:#FFF;}
    .option-deviation tbody tr:nth-child(even){--row-background:#F7F9FB;}
    .option-deviation td{background:var(--row-background);}
    .option-deviation tbody tr:hover{--row-background:#EDF7F5;}
    .option-deviation th:first-child,.option-deviation td:first-child{position:sticky;left:0;box-shadow:1px 0 0 #DCE5ED,5px 0 10px -8px #243B50;}
    .option-deviation td:first-child{z-index:2;}
    .option-deviation th:first-child{z-index:7;}
    .option-deviation .deviation-progress{display:block;font-size:12px;font-weight:700;color:#0F766E;}
    .option-deviation .deviation-progress-track{display:block;margin-top:8px;height:5px;border-radius:3px;background:#DCECE8;overflow:hidden;}
    .option-deviation .deviation-progress-track i{display:block;height:100%;background:#249C86;}
    .option-detail-table table{min-width:1980px;}
    .option-deviation .rank-activity-col{width:360px;}
    @media(max-width:760px){.option-deviation .rank-activity-col{width:220px;}}
    .option-deviation tbody tr:last-child td{border-bottom:0;}
    .option-deviation .deviation-rank{display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:8px;background:#E8EEF3;color:#466177;font-weight:700;font-size:11px;}
    .option-deviation tbody tr:first-child .deviation-rank{background:#FCE5DD;color:#A53D22;}
    .option-deviation .deviation-id{display:inline-block;font-size:10px;font-weight:700;color:#0F766E;background:#E5F3F0;border-radius:5px;padding:2px 7px;margin-bottom:7px;}
    .option-deviation .deviation-name{display:block;font-weight:600;color:#17364A;white-space:normal;overflow-wrap:anywhere;}
    .option-deviation .deviation-state{display:inline-block;padding:4px 8px;border-radius:6px;font-size:10px;font-weight:700;white-space:normal;}
    .option-deviation .deviation-state.active{background:#FFF3DE;color:#925B0D;}
    .option-deviation .deviation-state.done{background:#DCF5E5;color:#166534;}
    .option-deviation .deviation-state.pending{background:#E8EEF3;color:#52667C;}
    .option-deviation .deviation-money{font-weight:600;color:#0F766E;font-variant-numeric:tabular-nums;}
    .option-deviation .deviation-date{font-size:11px;font-variant-numeric:tabular-nums;}
    .option-deviation .deviation-days{display:block;color:#AD432D;font-weight:750;font-size:17px;line-height:1.3;white-space:nowrap;}
    .option-deviation .deviation-days small{font-size:10px;font-weight:500;}
    .option-deviation .deviation-track{display:block;margin-top:9px;width:100%;height:4px;background:#F5E3DC;border-radius:3px;overflow:hidden;}
    .option-deviation .deviation-track i{display:block;height:100%;background:#D47C5F;border-radius:3px;}
    .option-deviation .deviation-foot{padding:12px 24px;border-top:1px solid #E7EDF2;color:#657D8F;font-size:10px;line-height:1.6;}
    </style>'''


def render_technical_detail_table(detail):
    """Full wrapped text with a sticky header and first column in one viewport."""
    names = {'_delay': 'Desvío previsto (días)', '_progress': 'Avance físico',
             'Presupuesto vigente': f'Presupuesto vigente · {currency_code()}'}
    widths = [150, 180, 200, 80, 390, 130, 140, 170, 130, 130, 130, 150]
    body = []
    for _, row in detail.iterrows():
        cells = []
        for field in detail.columns:
            value, css_class = row[field], ''
            missing = pd.isna(value) or not str(value).strip()
            content = 'Sin informar' if missing else html.escape(str(value))
            if field in ['Inicio base', 'Fin base', 'Fin previsto actual']:
                css_class = 'deviation-date'
                content = 'Sin informar' if missing else pd.Timestamp(value).strftime('%d-%m-%Y')
            elif field == 'Presupuesto vigente':
                css_class, content = 'deviation-money', html.escape(money(value))
            elif field == 'Estado por avance':
                state_class = {'Completado': 'done', 'En curso': 'active', 'Pendiente': 'pending'}.get(str(value), 'pending')
                content = f'<span class="deviation-state {state_class}">{content}</span>'
            elif field == 'ID':
                content = f'<span class="deviation-id">{content}</span>'
            elif field == 'Actividad / entregable':
                content = f'<span class="deviation-name">{content}</span>'
            elif field == '_delay' and not missing:
                days = float(value)
                content = f'<span class="deviation-days">{days:+g} <small>días</small></span>' if days > 0 else f'{days:g} días'
            elif field == '_progress' and not missing:
                progress = float(value)
                content = f'<span class="deviation-progress">{progress:.1f}%</span>'.replace('.', ',')
                content += f'<span class="deviation-progress-track"><i style="width:{min(100, max(0, progress)):.2f}%"></i></span>'
            cells.append(f'<td class="{css_class}">{content}</td>')
        body.append('<tr>' + ''.join(cells) + '</tr>')
    columns = ''.join(f'<col style="width:{width}px">' for width in widths)
    headings = ''.join(f'<th scope="col">{html.escape(names.get(field, field))}</th>' for field in detail.columns)
    budget = detail['Presupuesto vigente']
    st.html(_technical_table_styles()
        + '<div class="option-deviation option-detail-table"><div class="deviation-head"><div>'
        + '<span class="deviation-eyebrow">ACTIVIDADES Y COSTOS</span><div class="deviation-title">Detalle del cronograma</div></div>'
        + f'<div class="deviation-summary"><div><b>{len(detail)}</b><span>actividades seleccionadas</span></div>'
        + f'<div><b>{html.escape(money(budget.sum(min_count=1)))}</b><span>Presupuesto vigente · {currency_code()}</span></div></div></div>'
        + '<div class="deviation-scroll" tabindex="0" role="region" aria-label="Detalle del cronograma con encabezados y primera columna fijos">'
        + '<table aria-label="Detalle del cronograma"><colgroup>' + columns + '</colgroup><thead><tr>'
        + headings + '</tr></thead><tbody>' + ''.join(body) + '</tbody></table></div>'
        + f'<div class="deviation-foot">{budget.notna().sum()} actividades con monto informado · Montos en {currency_code()} · Fuente: Costos, vinculada por ID.'
        + ' Desplázate dentro del recuadro: los encabezados y la primera columna permanecen visibles. Los textos se muestran completos.</div></div>')


def render_technical_deviation_ranking(tasks):
    st.caption('Respeta los selectores del cronograma. Identifica las diez actividades con mayor diferencia entre el fin previsto actual y el fin de la línea base. Este ranking ayuda a priorizar la revisión de plazos; mide desvío previsto, no el atraso real de cierre.')
    delayed = technical_deviation_rows(tasks)
    if delayed.empty:
        st.info('No hay actividades con desvío previsto positivo para mostrar en el ranking.')
        return

    def safe(value):
        return 'Sin informar' if pd.isna(value) or not str(value).strip() else html.escape(str(value))

    def date(value):
        return 'Sin informar' if pd.isna(value) else pd.Timestamp(value).strftime('%d-%m-%Y')

    maximum = float(delayed['_delay'].max())
    body = []
    for rank, (_, row) in enumerate(delayed.iterrows(), 1):
        state = safe(row['Estado por avance'])
        state_class = {'Completado': 'done', 'En curso': 'active', 'Pendiente': 'pending'}.get(str(row['Estado por avance']), 'pending')
        days = float(row['_delay'])
        dates_html = ''.join(f'<td class="deviation-date">{date(row[field])}</td>' for field in ['Fin base', 'Fin previsto actual', 'Fin real'])
        body.append(
            f'<tr><td class="deviation-activity"><span class="deviation-rank">{rank:02d}</span> '
            f'<span class="deviation-id">{safe(row["ID"])}</span>'
            f'<span class="deviation-name">{safe(row["Actividad / entregable"])}</span></td>'
            f'<td>{safe(row["Sistema"])}</td><td><span class="deviation-state {state_class}">{state}</span></td>'
            f'<td class="deviation-money">{html.escape(money(row["Presupuesto referencia"]))}</td>'
            f'{dates_html}<td><span class="deviation-days">+{days:g} <small>días</small></span>'
            f'<span class="deviation-track"><i style="width:{days / maximum * 100:.2f}%"></i></span></td></tr>'
        )
    st.html(_technical_table_styles()
    + '<div class="option-deviation is-ranking"><div class="deviation-head"><div>'
    + '<span class="deviation-eyebrow">CONTROL DE PLAZOS</span><div class="deviation-title">Actividades con mayor desvío previsto</div></div>'
    + f'<div class="deviation-summary"><div><b>{len(delayed):02d}</b><span>actividades en el ranking</span></div>'
    + f'<div><b>+{maximum:g} días</b><span>mayor desvío previsto</span></div></div></div>'
    + '<div class="deviation-scroll" tabindex="0" role="region" aria-label="Ranking de desvío previsto con desplazamiento horizontal">'
    + '<table aria-label="Top 10 de actividades por desvío previsto"><colgroup>'
    + '<col class="rank-activity-col"><col style="width:12%"><col style="width:9%">'
    + '<col style="width:10%"><col style="width:8%"><col style="width:8%"><col style="width:8%"><col style="width:9%">'
    + '</colgroup><thead><tr><th scope="col">Posición / ID / Actividad y entregable</th><th scope="col">Sistema</th>'
    + f'<th scope="col">Estado por avance</th><th scope="col">Referencia · {currency_code()}</th>'
    + '<th scope="col">Fin base</th><th scope="col">Fin previsto actual</th><th scope="col">Fin real</th><th scope="col">Desvío previsto</th>'
    + '</tr></thead><tbody>' + ''.join(body) + '</tbody></table></div>'
    + '<div class="deviation-foot">Días calendario · Fin previsto actual menos fin base · Desplázate dentro del recuadro: encabezados, posición y actividad permanecen visibles.</div></div>')


def technical_view(tasks):
    render_milestone_overview(tasks)
    timeline_scope = render_technical_timeline(tasks)
    render_technical_deviation_ranking(timeline_scope)
    with st.expander('Detalle técnico y evidencia'):
        fields = ['ID','Actividad / entregable','Entidad responsable','Responsable persona','Estado informado','Avance físico','Predecesoras (ID)','Evidencia / aceptación','Liberación técnica','Acción requerida']
        st.dataframe(tasks.reindex(columns=fields),hide_index=True,use_container_width=True)
        if 'Liberación técnica' not in tasks:
            st.caption('La fuente actual no incluye Liberación técnica; esa columna se mantiene sin informar.')


def pmo_view(tasks):
    approved=tasks['Base aprobada'].str.casefold().isin(['sí','si'])
    reconciled=tasks['Registros conciliados'].eq('Validado')
    inconsistent=tasks['Estado / avance actual'].fillna('').str.casefold().ne('consistente')
    missing_owner=tasks['Responsable persona'].str.strip().eq('')
    metrics([
        ('Bases aprobadas',f'{approved.sum()} / {len(tasks)}','Presupuesto revisado y aprobado'),
        ('Registros conciliados',f'{reconciled.sum()} / {len(tasks)}','Costos y pagos completos al corte'),
        ('Estado / avance por revisar',str(inconsistent.sum()),'Inconsistencias de Revision'),
        ('Sin responsable persona',str(missing_owner.sum()),'Asignación pendiente'),
    ])
    st.subheader('Control económico validado')
    st.caption('Consulta el costo registrado, la estimación al cierre y los indicadores de desempeño económico. Se calculan cuando la selección cuenta con bases aprobadas y registros conciliados; los datos pendientes conservan su condición de no validados.')
    economic_ready=approved & reconciled
    complete=economic_ready.all()
    def aggregate(field):
        return tasks[field].sum(min_count=1) if complete and tasks[field].notna().all() else np.nan
    ac,ev,pv=aggregate('AC económico'),aggregate('EV'),aggregate('PV')
    cpi=ev/ac if pd.notna(ac) and ac>0 and pd.notna(ev) else np.nan
    spi=ev/pv if pd.notna(pv) and pv>0 and pd.notna(ev) else np.nan
    metrics([
        ('AC económico',money(ac),'Costo monetario más aportes valorizados'),
        ('EAC económico',money(aggregate('EAC económico')),'Costo final estimado'),
        ('CPI','Sin validar' if pd.isna(cpi) else f'{cpi:.2f}','EV / AC económico'),
        ('SPI','Sin validar' if pd.isna(spi) else f'{spi:.2f}','EV / PV'),
    ])
    if not complete:st.info('La selección aún requiere aprobación de bases y conciliación. Los indicadores económicos permanecen sin validar; el avance físico se consulta por separado.')
    actions=pd.DataFrame({'Acción':['Aprobar base','Conciliar registros','Asignar persona','Revisar estado / avance','Respaldar cierres'], 'Actividades':[int((~approved).sum()),int((~reconciled).sum()),int(missing_owner.sum()),int(inconsistent.sum()),int((tasks['_progress'].ge(100)&tasks['Evidencia / aceptación'].str.strip().eq('')).sum())]})
    st.subheader('Prioridades de control')
    st.caption('Identifica cuántas actividades requieren aprobación, conciliación, asignación de responsable o revisión de evidencia. Una misma actividad puede necesitar más de una acción de control.')
    chart(px.bar(actions,x='Actividades',y='Acción',orientation='h',color_discrete_sequence=['#B7791F']),'actions')
    st.subheader('Matriz de validación y seguimiento')
    st.caption('Revisa por actividad el presupuesto, el estado de validación y la acción pendiente. Usa esta matriz para localizar los registros que necesitan respaldo o corrección antes de validar el análisis económico.')
    st.dataframe(tasks[['ID','Actividad / entregable','Hito objetivo','Sistema','Base aprobada','Registros conciliados','Presupuesto referencia','AC económico','EAC económico','Estado / avance actual','Acción requerida']],hide_index=True,use_container_width=True,column_config=currency_column_config(tasks))
    st.download_button('Descargar análisis PMO',data=currency_export(tasks.drop(columns=[c for c in tasks if c.startswith('_')])).to_csv(index=False).encode('utf-8-sig'),file_name='opcion_analisis_pmo.csv',mime='text/csv',key='option4_download')


def render_source_context(cutoff,fetched_at):
    rate=f'{exchange_rate():,.2f}'.replace(',','X').replace('.',',').replace('X','.')
    with st.container(key='option4_source_context'):
        context_col,source_col=st.columns([3,1])
        with context_col:
            st.html('<div class="option-source-strip"><b>'+currency_code()+'</b><span>1 USD = '+rate+' CLP</span>'
                '<span>Corte '+cutoff.strftime('%d-%m-%Y')+'</span></div>')
        with source_col:
            with st.popover('Fuente y actualización',use_container_width=True):
                st.markdown('**Consulta:** '+fetched_at+' · Santiago')
                st.markdown('**Corte del documento:** '+cutoff.strftime('%d-%m-%Y'))
                st.caption('Sin recarga automática periódica. Usa Actualizar todo para recargar las fuentes; los controles recalculan la vista al usarlos. Los montos provienen de Costos; las fechas y actividades, de Plan.')
                st.link_button('Abrir documento fuente',SOURCE+'?output=csv')


def render_analysis_option(refresh_nonce, render_navigation):
    with st.container(key='analysis_option'):
        st.html('<style>'+Path(__file__).with_name('assets').joinpath('analysis_option.css').read_text()+'</style>')
        def choose(value):st.session_state['option4_view']=value
        render_navigation(VIEWS,st.session_state.get('option4_view'),choose,'option4_subnav',heading='Del capital a la creación de valor',description='Explora las cinco dimensiones de decisión: capital, ejecución, control, negocio conjunto e inversión exclusiva de 80 kW.',variant='secondary')
        view=st.session_state.get('option4_view')
        if view is None:
            st.info('Selecciona una vista para revisar capital, avance técnico, costos o valorización financiera.')
            return
        if view == 'valuation':
            render_valuation10(refresh_nonce)
            return
        if view == 'valuation80':
            from simulation_integration import render_versioned_valuation80
            render_versioned_valuation80(refresh_nonce, render_valuation80)
            return
        if view == 'capital':
            st.subheader(next(item[2] for item in VIEWS if item[0] == view))
            current_tab=render_disbursement_calendar(refresh_nonce)
            # The legacy milestone cards and downstream panels belong only to
            # Calendario actual. They must not appear below Flujos del proyecto.
            with current_tab:
                render_workbook_analysis(view,refresh_nonce)
            return
        render_workbook_analysis(view,refresh_nonce)


def render_workbook_analysis(view,refresh_nonce):
    try:
        with st.spinner('Consultando el documento de análisis…'):
            tasks,cash,cutoff,fetched_at=load_workbook(refresh_nonce)
    except Exception as exc:
        st.error(f'No se pudo cargar el documento de análisis: {exc}')
        return
    tasks, cash = convert_workbook(tasks, cash, number)
    title=next(item[2] for item in VIEWS if item[0]==view)
    if view != 'capital':
        st.subheader(title)
    render_source_context(cutoff,fetched_at)
    render_cost_reconciliation_notice(tasks)
    scoped=tasks.copy() if view in ('technical', 'capital') else filters(tasks,view)
    if scoped.empty:
        st.info('No hay actividades para la selección.')
        return
    if view=='capital':capital_view(scoped,cash,cutoff)
    elif view=='technical':technical_view(scoped)
    else:pmo_view(scoped)
