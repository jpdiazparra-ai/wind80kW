"""HTML explorers over the existing capital and commercial aggregates."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from calendar_html import _number
from display_currency import currency_code


def _text(value, default=''):
    return default if pd.isna(value) or not str(value).strip() else str(value).strip()


def cash_explorer_payload(summary, dimension, tasks=None, cash=None, categories=None,
                          title='Caja pendiente de cubrir', subtitle='', kind='cash'):
    groups = []
    for _, row in summary.iterrows():
        known = [value for value in (_number(row['Caja validada']), _number(row['Caja por validar'])) if value is not None]
        groups.append({'id': _text(row[dimension], 'Sin clasificar'),
            'first': _number(row['Caja validada']), 'second': _number(row['Caja por validar']),
            'total': sum(known) if known else None,
            'reference': _number(row.get('Presupuesto referencia')),
            'count': _number(row.get('Actividades')), 'progress': _number(row.get('Avance físico %'))})
    records = []
    if tasks is not None and cash is not None:
        totals = cash.groupby('ID actividad')[['Pendiente validado CLP','Referencia por validar CLP']].sum(min_count=1)
        categories = tasks[dimension] if categories is None else categories
        for index, row in tasks.iterrows():
            ident = row['ID']
            first = _number(totals.loc[ident, 'Pendiente validado CLP']) if ident in totals.index else None
            second = _number(totals.loc[ident, 'Referencia por validar CLP']) if ident in totals.index else None
            known = [v for v in (first, second) if v is not None]
            records.append({'id': str(ident), 'group': _text(categories.loc[index], 'Sin clasificar'),
                'label': _text(row.get('Actividad / entregable'), str(ident)),
                'package': _text(row.get('Paquete / línea'), 'Sin paquete'),
                'project': _text(row.get('Proyecto')), 'included': ident in totals.index,
                'paymentStatus': _text(row.get('Estado de pago caja')), 'first': first, 'second': second,
                'reference': _number(row.get('Presupuesto referencia')),
                'total': sum(known) if known else None})
    return {'kind': kind, 'title': title, 'subtitle': subtitle, 'dimension': dimension,
        'currency': currency_code(), 'unit': '', 'money': True, 'groups': groups, 'rows': records,
        'firstLabel': 'Caja validada', 'secondLabel': 'Por validar',
        'referenceLabel': 'Presupuesto de referencia',
        'totalLabel': 'Caja pendiente · alcance completo',
        'note': 'Saldos incluidos en caja, descontados los pagos registrados. El presupuesto de referencia se consulta por separado. Una actividad pagada o sin inclusión activa puede conservar presupuesto sin aportar saldo de caja; no significa que falte su costo. Los importes ausentes no equivalen a cero.'}


def commercial_explorer_payload(summary, scope, project, mode):
    groups = [{'id': _text(row['Sistema'], 'Sin clasificar'),
        'first': _number(row['Monto comercial · CLP']), 'second': _number(row['Monto no comercial · CLP']),
        'total': _number(row['Monto comercial · CLP']), 'reference': None,
        'count': _number(row['Actividades']), 'coverage': _number(row['Cobertura %']),
        'hours': _number(row['HH'])} for _, row in summary.iterrows()]
    records = [{'id': str(row['ID']), 'group': _text(row['Sistema'], 'Sin clasificar'),
        'label': _text(row.get('Actividad / entregable'), str(row['ID'])),
        'package': _text(row.get('Paquete / línea'), 'Sin paquete'),
        'project': _text(row.get('Proyecto')), 'first': _number(row['Comercial anterior']),
        'second': _number(row.get('Presupuesto vigente')), 'reference': _number(row.get('Presupuesto referencia')),
        'total': _number(row['Comercial anterior'])} for _, row in scope.iterrows()]
    return {'kind': 'commercial', 'title': 'Composición del costo comercial',
        'subtitle': project+' · '+mode+' · Partidas Aplica de Costos', 'dimension': 'Sistema',
        'currency': currency_code(), 'unit': '', 'money': True, 'groups': groups, 'rows': records,
        'firstLabel': 'Monto comercial', 'secondLabel': 'Presupuesto vigente',
        'referenceLabel': 'Presupuesto de referencia', 'totalLabel': 'Monto comercial · alcance completo',
        'note': 'Comercial anterior y Presupuesto vigente de Costos, solo partidas Aplica del alcance seleccionado. No se multiplican de nuevo por cantidad. La variación compara presupuesto con comercial, cuando ambos importes están informados.'}


def comparison_explorer_payload(frame, metric_field, metric, by_line=False):
    groups = []
    for _, row in frame.iterrows():
        first, second = _number(row[f'{metric_field} 10']), _number(row[f'{metric_field} 80'])
        known = [value for value in (first, second) if value is not None]
        groups.append({'id': _text(row['Sistema']) + (' · '+_text(row['Paquete / línea']) if by_line else ''),
            'first': first, 'second': second, 'total': sum(known) if known else None,
            'reference': None, 'count': _number(row['Partidas 10'] + row['Partidas 80']),
            'coverage10': _number(row['Cobertura % 10']), 'coverage80': _number(row['Cobertura % 80']),
            'perKw': _number(row.get('Variación por kW %')), 'comparability': _text(row.get('Comparabilidad'))})
    return {'kind': 'compare', 'title': '10 kW frente a 80 kW', 'subtitle': metric+' · misma escala para ambas turbinas',
        'dimension': 'Sistema y línea' if by_line else 'Sistema', 'currency': currency_code(),
        'unit': 'HH/kW' if metric_field == 'HH/kW' else 'HH' if metric_field == 'HH' else '/kW' if metric_field == 'Costo/kW' else '',
        'money': metric_field not in ('HH', 'HH/kW'), 'groups': groups, 'rows': [],
        'firstLabel': 'Turbina 10 kW', 'secondLabel': 'Turbina 80 kW',
        'referenceLabel': '', 'totalLabel': 'Turbina 80 kW · indicador seleccionado',
        'note': 'Los importes y HH mantienen el alcance y los filtros elegidos. Una diferencia de costo por kW no demuestra ahorro validado si difieren la cobertura o el alcance técnico.'}


def build_explorer_html(payload):
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    for char, escaped in [('<', '\\u003c'), ('>', '\\u003e'), ('&', '\\u0026'),
                          ('\u2028', '\\u2028'), ('\u2029', '\\u2029')]:
        data = data.replace(char, escaped)
    return Path(__file__).with_name('assets').joinpath('capital_explorer.html').read_text().replace('__EXPLORER_DATA__', data)


@st.cache_resource
def _component():
    return components.declare_component('capital_finance_explorer_v1',
        path=str(Path(__file__).with_name('assets') / 'explorer_component'))


def render_explorer(payload, key):
    _component()(html=build_explorer_html(payload), key='capital_explorer_'+key, default=None)
