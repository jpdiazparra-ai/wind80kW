"""Interactive cash calendar: present the published schedule without inferring payments."""
import json
import math
import re
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components


def _number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _date(value, month=False):
    if pd.isna(value):
        return None
    return pd.Timestamp(value).strftime('%Y-%m' if month else '%Y-%m-%d')


def calendar_payload(monthly, milestones=None, cash=None, currency='CLP', cutoff=None, criteria=(), turbine='Ambas turbinas'):
    months = []
    for _, row in monthly.sort_values('_month').iterrows():
        months.append({'month': _date(row['_month'], True),
                       'valid': _number(row['Pendiente validado CLP']),
                       'pending': _number(row['Referencia por validar CLP'])})
    events = []
    if milestones is not None and not milestones.empty:
        for _, row in milestones.dropna(subset=['Fin previsto actual']).drop_duplicates(
                ['Paquete / línea', 'Fin previsto actual']).iterrows():
            events.append({'date': _date(row['Fin previsto actual']),
                           'label': str(row['Paquete / línea']), 'id': str(row['ID'])})
    rows = []
    if cash is not None:
        for _, row in cash.iterrows():
            valid = _number(row.get('Pendiente validado CLP'))
            pending = _number(row.get('Referencia por validar CLP'))
            month = _date(row.get('_month', pd.NaT), True)
            known = valid is not None or pending is not None
            reason = 'Sin fecha válida' if not month else 'Sin importe calendarizado' if not known else ''
            alert = str(row.get('Alerta caja', '') or '').strip()
            layer = row.get('Capas del Archivo', '')
            layer = 'Sin capa asignada' if pd.isna(layer) or not str(layer).strip() else str(layer).strip()
            package = row.get('Paquete / línea', '')
            package = 'Sin paquete asignado' if pd.isna(package) or not str(package).strip() else str(package).strip()
            rows.append({'id': str(row['ID actividad']),
                         'label': str(row.get('Concepto / cuota', '')),
                         'layer': layer,
                         'package': package,
                         'month': month, 'date': _date(row.get('_date', pd.NaT)),
                         'valid': valid, 'pending': pending,
                         'balance': _number(row.get('Saldo pendiente CLP')),
                         'programmed': _number(row.get('Caja programada CLP')),
                         'excluded': not month or not known,
                         'reason': reason, 'alert': alert if alert not in ('—', 'nan') else ''})
    return {'directCosts': bool(cash.attrs.get('direct_costos')) if cash is not None else False, 'fx': cash.attrs.get('fx') if cash is not None else None, 'basis': cash.attrs.get('calendar_basis', 'published') if cash is not None else 'published', 'turbine': turbine, 'months': months, 'milestones': events, 'rows': rows, 'currency': currency,
            'cutoff': _date(cutoff) if cutoff is not None else None, 'criteria': list(criteria)}


def _safe_json(value):
    data = json.dumps(value, ensure_ascii=False, allow_nan=False)
    for char, escaped in [('<', '\\u003c'), ('>', '\\u003e'), ('&', '\\u0026'),
                          ('\u2028', '\\u2028'), ('\u2029', '\\u2029')]:
        data = data.replace(char, escaped)
    return data


@st.cache_resource
def calendar_model_assets():
    root = Path(__file__).parent
    model = json.loads((root / 'simulation_v2/data/ifc_80kw_mesh.json').read_text())
    library = (root / 'simulation_v2/assets/vendor/three.r158.min.js').read_text()
    return _safe_json(model), library.replace('</script', '<\\/script')


def build_calendar_html(payload):
    assets = Path(__file__).with_name('assets')
    model, library = calendar_model_assets()
    replacements = {'CALENDAR_DATA': _safe_json(payload), 'CALENDAR_MODEL': model,
                    'CALENDAR_THREE': library, 'CALENDAR_MODEL_JS': (assets / 'calendar_model.js').read_text()}
    return re.sub(r'__(CALENDAR_DATA|CALENDAR_MODEL|CALENDAR_THREE|CALENDAR_MODEL_JS)__',
                  lambda match: replacements[match.group(1)], (assets / 'capital_calendar.html').read_text())


@st.cache_resource
def _component():
    return components.declare_component('capital_disbursement_calendar_v1',
        path=str(Path(__file__).with_name('assets') / 'calendar_component'))


def render_calendar_html(monthly, milestones=None, cash=None, currency='CLP', cutoff=None, criteria=(), turbine='Ambas turbinas'):
    payload = calendar_payload(monthly, milestones, cash, currency, cutoff, criteria, turbine)
    _component()(html=build_calendar_html(payload), key='option4_capital_calendar_html', default=None)
