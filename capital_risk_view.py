"""Editable funding risk scenarios for the calendar's current turbine scope."""
import html
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from capital_risk import CapitalRiskSettings, PRESETS, simulate_capital
from display_currency import amount, currency_code
from capital_risk_state import applied_inputs, save_inputs
from risk_assumptions_html import assumptions_html
from html_download import html_download_button

PREFIX = 'capital_cash_risk'
NAVY, TEAL, GOLD = '#254b65', '#26837b', '#bd8c3a'


@st.cache_data(show_spinner=False, max_entries=12)
def _run(cash, settings, samples, confidence, sampling='random'):
    return simulate_capital(cash, settings, samples=samples, confidence=confidence, sampling=sampling)


def _chart(fig, title, height=340):
    fig.update_layout(title=dict(text=title, font=dict(size=15, color=NAVY)), height=height,
        paper_bgcolor='white', plot_bgcolor='white', font=dict(color=NAVY, size=11),
        margin=dict(l=10, r=15, t=55, b=30), legend=dict(orientation='h', y=1.14, x=0),
        hovermode='x unified', separators=',.')
    fig.update_yaxes(title_text=currency_code(), gridcolor='#e9eff2', rangemode='tozero')
    fig.update_xaxes(showgrid=False)
    return fig


def _figures(result):
    rows = result['monthly']; x = rows['Mes']
    fig = go.Figure()
    fig.add_scatter(x=x, y=rows['P10 gasto mensual'], line=dict(width=0), name='P10 de gasto', showlegend=False, hoverinfo='skip')
    fig.add_scatter(x=x, y=rows['P90 gasto mensual'], fill='tonexty', fillcolor='rgba(189,140,58,.13)',
        line=dict(width=0), name='Banda P10–P90 de gasto', hovertemplate='P90 gasto: %{y:,.0f}')
    fig.add_bar(x=x, y=rows['Base calendarizada'], name='Base calendarizada', marker_color='#cfdae1')
    fig.add_bar(x=x, y=rows['Inversión propuesta'], name='Inversión propuesta', marker_color=TEAL)
    fig.update_layout(barmode='group', bargap=.28)
    _chart(fig, 'Plan de inversión por mes · '+currency_code())
    fig.update_xaxes(tickformat='%b %Y')
    hist = go.Figure(go.Histogram(x=result['totals'], nbinsx=45, histnorm='probability',
        marker_color=TEAL, marker_line_color='white', marker_line_width=.5,
        hovertemplate='Inversión total: %{x:,.0f}<br>Frecuencia: %{y:.1%}<extra></extra>'))
    for value, text, color in [(result['base'], 'Base', GOLD), (result['proposed'], 'P'+str(int(result['confidence'])), NAVY)]:
        hist.add_vline(x=value, line_dash='dash', line_color=color, annotation_text=text)
    _chart(hist, 'Distribución de la inversión total · '+currency_code())
    hist.update_yaxes(title_text='Proporción de simulaciones', tickformat='.0%')
    hist.update_xaxes(title_text=currency_code())
    return fig, hist


def _method(result):
    return [
        'Los rangos son supuestos exploratorios editables; no están calibrados con un historial del proyecto.',
        'Cada simulación aplica un sobrecosto triangular común a todas las partidas. Un imprevisto común ocurre con la probabilidad indicada; su impacto triangular se reparte proporcionalmente a los importes base.',
        'Cada partida puede retrasarse de manera independiente: si ocurre, se desplaza entre 1 y el máximo de meses con igual probabilidad. Su costo adicional es importe base × meses de retraso × tasa mensual. Ese costo se paga con la partida desplazada.',
        'Sobrecosto, evento imprevisto y retrasos se muestrean independientemente entre sí. Los shocks comunes correlacionan los costos de las partidas. No se modelan dependencias técnicas entre retrasos.',
        'La inversión acumulada propuesta es el percentil elegido de la necesidad acumulada. La propuesta de cada mes es su incremento; su suma coincide con el percentil de inversión total. Supone que la caja no utilizada se conserva para meses siguientes.',
        'El percentil elegido describe el total y cada fecha por separado; no asegura cubrir toda la trayectoria simultáneamente. La cobertura conjunta indicada se mide sobre los escenarios simulados. Los percentiles mensuales de gasto no se suman para recomendar el total.',
        result.get('basis_note') or 'Solo se incluyen importes calendarizados con fecha. Saldos fuera del gráfico y montos ausentes no se estiman. Los meses de extensión permiten visualizar los retrasos. No se descuentan fondos disponibles ni aportes futuros: se estima inversión bruta pendiente, no una brecha neta de financiación.',
        'La moneda es la seleccionada en el tablero; no se vuelve a convertir ni se simula tipo de cambio. No incluye inflación, impuestos ni nuevos costos que no estén en la base o en los riesgos ingresados.',
    ]


def _report(result, comparison, turbine, figures, preset, method='Monte Carlo'):
    scope = html.escape(turbine); code = currency_code()
    def report_amount(value):
        if pd.isna(value):
            return 'Sin informar'
        formatted = f'{value:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
        return ('US$ ' if code == 'USD' else '$ ') + formatted

    table = result['monthly'].copy(); table['Mes'] = table['Mes'].dt.strftime('%Y-%m')
    fmt = {c: report_amount for c in table if c != 'Mes'}
    comparison_fmt = {c: report_amount for c in comparison if c != 'Escenario'}
    chart, hist = (go.Figure(figure) for figure in figures)
    chart.update_yaxes(tickformat=',.2f')
    chart.update_traces(hovertemplate='%{y:,.2f}<extra>%{fullData.name}</extra>')
    hist.update_xaxes(tickformat=',.2f')
    hist.update_traces(hovertemplate='Inversión total: %{x:,.2f}<br>Frecuencia: %{y:.1%}<extra></extra>')
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Simulación '+html.escape(method)+' · '+scope+'</title><style>body{font:14px/1.6 system-ui;color:#19394b;max-width:1300px;margin:30px auto;padding:0 20px}h1,h2{color:#254b65}table{border-collapse:collapse;width:100%;font-size:12px}td,th{padding:9px;border-bottom:1px solid #dce7eb;text-align:right}td:first-child,th:first-child{text-align:left}th{background:#f2f6f7}.table{overflow:auto}li{margin:8px 0}</style></head><body><h1>Simulación '+html.escape(method)+' · inversión</h1><p>'+scope+' · '+html.escape(preset)+' · '+code+' · '+str(result['samples'])+' simulaciones · Semilla '+str(result['seed'])+'</p>'
        '<h2>Inversión propuesta: '+html.escape(report_amount(result['proposed']))+'</h2><p>Base: '+html.escape(report_amount(result['base']))+' · Reserva: '+html.escape(report_amount(result['reserve']))+' · P'+str(int(result['confidence']))+' · Cobertura conjunta mensual: '+f"{result['path_coverage']:.1%}"+'</p>'
        +chart.to_html(full_html=False, include_plotlyjs=True)+hist.to_html(full_html=False, include_plotlyjs=False)
        +'<h2>Inversión por mes</h2><div class="table">'+table.to_html(index=False, formatters=fmt, na_rep='Sin informar', border=0)+'</div>'
        +'<h2>Escenarios</h2>'+comparison.to_html(index=False, formatters=comparison_fmt, na_rep='Sin informar', border=0)+'<h2>Supuestos utilizados</h2>'+assumptions_html(method,{'settings':result['settings'],'preset':preset,'samples':result['samples'],'confidence':result['confidence'],'seed':result['seed']})
        +'<p>Partidas simuladas: '+str(result['included'])+' · Fuera del cálculo: '+str(result['excluded'])+' · Saldo informado fuera: '+html.escape(report_amount(result['excluded_balance']))+'</p><h2>Método y alcance</h2><ul>'
        +''.join('<li>'+html.escape(text)+'</li>' for text in _method(result))+'</ul></body></html>')


def risk_controls(prefix, sobol=False, state_key=None):
    saved = applied_inputs(state_key or ('Sensibilidad Sobol' if sobol else 'Monte Carlo'))
    preset = st.radio('Escenario de riesgo', list(PRESETS), index=list(PRESETS).index(saved.get('preset', 'Referencia')), horizontal=True, key=prefix+'_preset')
    defaults = saved['settings'] if saved.get('preset') == preset else PRESETS[preset]
    key = prefix+'_'+preset
    with st.form(prefix+'_form'):
        ranges = pd.DataFrame({'Riesgo': ['Sobrecosto sobre la base · %', 'Impacto si ocurre un imprevisto · %'],
            'Mínimo': [defaults.overrun[0], defaults.incident[0]],
            'Más probable': [defaults.overrun[1], defaults.incident[1]],
            'Máximo': [defaults.overrun[2], defaults.incident[2]]})
        st.caption('Rangos triangulares · mínimo, valor más probable y máximo. Los porcentajes se aplican al importe base.')
        edited = st.data_editor(ranges, hide_index=True, use_container_width=True, disabled=['Riesgo'],
            **({'row_height':24,'height':88} if prefix.startswith('project_flow_') else {}),
            key=key+'_ranges', column_config={name: st.column_config.NumberColumn(min_value=0., max_value=200., format='%.1f', required=True)
                for name in ['Mínimo', 'Más probable', 'Máximo']})
        a, b, c = st.columns(3)
        with a:
            incident_prob = st.number_input('Probabilidad de imprevisto · %', 0., 100., defaults.incident_probability, step=5., key=key+'_incident')
            delay_prob = st.number_input('Probabilidad de retraso por partida · %', 0., 100., defaults.delay_probability, step=5., key=key+'_delay')
        with b:
            max_delay = st.number_input('Retraso máximo · meses', 0, 12, defaults.max_delay, key=key+'_months')
            delay_cost = st.number_input('Costo adicional por mes de retraso · %', 0., 50., defaults.delay_cost, step=.25, key=key+'_cost')
        with c:
            confidence = st.selectbox('Percentil para proponer inversión', [50, 80, 90, 95], index=[50,80,90,95].index(saved.get('confidence',80)), format_func=lambda n: 'P'+str(n), key=prefix+'_confidence')
            samples = st.selectbox('Muestras base' if sobol else 'Número de simulaciones', [512, 1024, 2048, 4096] if sobol else [1000, 5000, 10000], index=([512,1024,2048,4096] if sobol else [1000,5000,10000]).index(saved.get('samples',2048 if sobol else 5000)), key=prefix+'_samples')
        st.form_submit_button('Actualizar simulación', type='primary')
    values = edited[['Mínimo', 'Más probable', 'Máximo']].to_numpy(dtype=float)
    settings = CapitalRiskSettings(tuple(values[0]), tuple(values[1]), incident_prob, delay_prob, max_delay, delay_cost)
    settings.validate()
    return settings, preset, samples, confidence

def _render_probabilistic(cash, turbine, prefix=PREFIX, state_key='Monte Carlo', basis_note=None, return_data=False):
    method, filetag, sampling = 'Monte Carlo', 'monte_carlo', 'random'
    with st.container(border=True, key=prefix):
        with st.container(key=prefix+'_setup'):
            st.markdown('### Simulación de inversión · '+method)
            st.caption(turbine+' · Sobrecostos, retrasos e imprevistos sobre la caja calendarizada. Supuestos editables, sin modificar la fuente.')
            if basis_note:st.caption(basis_note)
            try:
                settings, preset, samples, confidence = risk_controls(prefix, state_key=state_key)
            except (ValueError, TypeError) as exc:
                st.info(str(exc)); return
        try:
            with st.spinner('Evaluando escenarios de inversión…'):
                result = _run(cash, settings, samples, confidence, sampling)
                comparison_results = {name: _run(cash, settings if name == preset else value, samples, confidence, sampling) for name, value in PRESETS.items()}
            if basis_note:result=dict(result,basis_note=basis_note)
        except (ValueError, TypeError) as exc:
            st.info(str(exc)); return
        save_inputs(state_key, settings=settings, preset=preset, samples=samples, confidence=confidence)
        st.caption(f"{result['samples']:,} simulaciones · {preset} con los supuestos enviados · semilla fija {result['seed']} · {result['included']} partidas. Cambia los supuestos y pulsa Actualizar simulación.")
        cards = [('Base calendarizada', result['base'], 'Sin riesgos adicionales'), ('Mediana simulada · P50', result['p50'], 'Centro de la distribución'),
            ('Inversión propuesta · P'+str(confidence), result['proposed'], 'Total a planificar bajo estos supuestos'), ('Reserva sobre la base', result['reserve'], f"{result['reserve']/result['base']:.1%} de la base")]
        if prefix.startswith('project_flow_'):
            cards = [('Presupuesto base · sin contingencia',result['base'],'Costo de las actividades antes de agregar contingencia'),
                ('Total estimado · P50',result['p50'],'Presupuesto base + contingencia del percentil 50'),
                ('Total a solicitar · P'+str(confidence),result['proposed'],'Presupuesto base + contingencia adicional'),
                ('Contingencia adicional · Monte Carlo',result['reserve'],f"{result['reserve']/result['base']:.1%} del presupuesto base; ya incluida en el total")]
        st.html('<div class="capital-risk-kpis">'+''.join('<div><span>'+label+'</span><strong>'+html.escape(amount(value))+'</strong><small>'+note+'</small></div>' for label, value, note in cards)+'</div>')
        if result['excluded']:
            st.warning(f"{result['excluded']} partidas quedan fuera por falta de fecha o importe calendarizado. Saldo informado: {amount(result['excluded_balance'])}. La propuesta no cubre esos saldos.")
        st.caption(f"Cobertura del total en esta muestra: {result['total_coverage']:.1%}. Cobertura conjunta de todos los meses: {result['path_coverage']:.1%}. La propuesta mensual permite conservar reservas no utilizadas entre meses.")
        figures = _figures(result)
        chart_tab, distribution_tab = st.tabs(['Inversión por mes', 'Riesgo del total'])
        with chart_tab: st.plotly_chart(figures[0], use_container_width=True, key=prefix+'_monthly', config={'displaylogo': False})
        with distribution_tab: st.plotly_chart(figures[1], use_container_width=True, key=prefix+'_distribution', config={'displaylogo': False})
        shown = result['monthly'].copy(); shown['Mes'] = shown['Mes'].dt.strftime('%Y-%m')
        st.dataframe(shown, hide_index=True, use_container_width=True,
            column_config={field: st.column_config.NumberColumn(field+' · '+currency_code(), format='%.2f' if currency_code() == 'USD' else '%.0f') for field in shown if field != 'Mes'})
        st.caption('Inversión propuesta = incremento mensual del percentil acumulado. Su suma coincide con el total propuesto; no es el percentil del gasto de cada mes. La banda del gráfico muestra el gasto mensual P10–P90, incluyendo desplazamientos por retraso.')
        comparison = pd.DataFrame([{'Escenario': name+(' · editado' if name == preset and settings != PRESETS[name] else ''),
            'Base': item['base'], 'Mediana P50': item['p50'], 'Inversión propuesta P'+str(confidence): item['proposed'],
            'Reserva': item['reserve']} for name, item in comparison_results.items()])
        with st.expander('Comparar escenarios y revisar método'):
            st.dataframe(comparison, hide_index=True, use_container_width=True,
                column_config={field: st.column_config.NumberColumn(field+' · '+currency_code(), format='%.2f' if currency_code() == 'USD' else '%.0f') for field in comparison if field != 'Escenario'})
            st.caption('La fila del escenario activo usa los supuestos enviados; las otras usan sus valores iniciales. Todos comparten base, número de simulaciones, percentil y semilla.')
            for name, initial in PRESETS.items():
                params = settings if name == preset else initial
                st.caption(f"{name}: sobrecosto {params.overrun} % · imprevisto {params.incident} %, probabilidad {params.incident_probability:g} % · retraso {params.delay_probability:g} %, máximo {params.max_delay} meses, costo {params.delay_cost:g} %/mes.")
            for text in _method(result): st.caption(text)
        exported = shown.copy()
        exported['Método'] = method; exported['Turbina'] = turbine; exported['Moneda'] = currency_code(); exported['Escenario'] = preset
        exported['Percentil'] = confidence; exported['Simulaciones'] = samples; exported['Semilla'] = result['seed']
        exported['Supuestos'] = json.dumps(result['settings'], ensure_ascii=False)
        left, right = st.columns(2)
        with left: st.download_button('Descargar plan simulado · CSV', exported.to_csv(index=False).encode('utf-8-sig'),
            file_name='inversion_'+filetag+'_'+turbine.replace(' ', '_')+'_'+currency_code()+'.csv', mime='text/csv', key=prefix+'_csv', on_click='ignore')
        report_html = _report(result, comparison, turbine, figures, preset, method)
        with right: html_download_button(report_html.encode('utf-8'),
            file_name='inversion_'+filetag+'_'+turbine.replace(' ', '_')+'_'+currency_code()+'.html', key=prefix+'_html', help='Descargar este análisis de Monte Carlo con los supuestos aplicados.')
        return {'html':report_html,'result':result,'currency':currency_code(),'preset':preset} if return_data else report_html


METHODS = ['Monte Carlo', 'Pruebas de estrés', 'Sensibilidad tornado', 'Sensibilidad Sobol']


def render_capital_risk(cash, turbine):
    key = 'capital_risk_method'
    if st.session_state.get(key) not in METHODS:
        st.session_state[key] = METHODS[0]
    def keep_method():
        value = st.session_state.get(key)
        if isinstance(value, list):
            value = value[0] if value else None
        st.session_state[key] = value if value in METHODS else METHODS[0]
    with st.container(key='capital_risk_method_selector'):
        method = st.segmented_control('Método de análisis de inversión', METHODS, key=key,
            selection_mode='single', on_change=keep_method, width='stretch') or METHODS[0]
    general_export = st.container(key='capital_risk_general_export')
    if method == 'Monte Carlo':
        _render_probabilistic(cash, turbine)
    else:
        from capital_risk_methods_view import render_additional_risk
        render_additional_risk(cash, turbine, method)

    from capital_risk_summary import render_general_download
    with general_export:
        render_general_download(cash, turbine)
