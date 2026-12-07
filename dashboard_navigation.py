"""Descriptive HTML navigation, keeping native Streamlit selection callbacks."""
import html
from pathlib import Path
import streamlit as st

CONTENTS = {
    'estado_actual': ['Desarrollo y madurez tecnológica', 'Evidencias y validación del piloto', 'Inversión ejecutada y brechas técnicas'],
    'opcion_analisis': ['Capital, cronograma y compras', 'Costos y seguimiento del proyecto', 'Evaluación de inversión · 10 y 80 kW'],
    'capital': ['Flujo de inversión y contingencia', 'Gantt y calendario de desembolsos', 'Simulaciones y despiece de compras'],
    'technical': ['Cronograma y dependencias', 'Avance, hitos y responsables', 'Evidencias de cierre'],
    'pmo': ['Presupuestos y aprobaciones', 'Conciliación de registros', 'Prioridades de control'],
    'valuation': ['Valor y rentabilidad · 10 kW', 'Aportes y participación de socios', 'Fabricación, resultados y caja'],
    'valuation80': ['Valor y rentabilidad · 80 kW', 'Aportes, socios y caja', 'Fabricación, activos y desarrollo'],
}
ACTIONS = {'estado_actual':'Abrir tecnología y piloto', 'opcion_analisis':'Abrir proyecto e inversión',
           'capital':'Abrir presupuesto y caja', 'technical':'Abrir hitos y avance',
           'pmo':'Abrir control de costos', 'valuation':'Abrir inversión 10 kW', 'valuation80':'Abrir inversión 80 kW'}


def render_dashboard_primary_navigation(cards, selected, on_select, key_prefix,
    heading='Elige qué necesitas revisar',
    description='Explora el desarrollo tecnológico o la planificación y evaluación de la inversión.',
    variant='primary', card_values=None, card_tags=None):
    style=Path(__file__).with_name('assets').joinpath('navigation_cards.css').read_text()
    st.html('<style>'+style+'</style>')
    navigation_key='dashboard_primary_navigation' if variant=='primary' else f'dashboard_subnavigation_{key_prefix}'
    with st.container(key=navigation_key):
        st.html(f'<div class="home-nav-heading"><div><h2>{html.escape(heading)}</h2>'
                f'<p>{html.escape(description)}</p></div><span class="home-nav-count">'
                f'{len(cards):02d} '+('ÁREAS' if variant=='primary' else 'VISTAS')+'</span></div>')
        columns=st.columns(len(cards),gap='medium')
        for index,(value,label,title,description) in enumerate(cards):
            active=selected==value
            with columns[index]:
                with st.container(border=True,key=f'dashboard_entry_{key_prefix}_{index}'):
                    items=(card_tags or {}).get(value) or CONTENTS.get(value,[])
                    listing='<ul class="home-nav-outcomes">'+''.join('<li>'+html.escape(item)+'</li>' for item in items)+'</ul>' if items else ''
                    amount=f'<div class="home-nav-financial-value">{html.escape(card_values[value])}</div>' if card_values and value in card_values else ''
                    st.html(f'<article class="home-nav-entry{" is-active" if active else ""}" aria-current="{"page" if active else "false"}">'
                        f'<div class="home-nav-top"><span class="home-nav-label">{html.escape(label)}</span><span class="home-nav-sequence">{index+1:02d}</span></div>'
                        f'<h3>{html.escape(title)}</h3>{amount}<p class="home-nav-description">{html.escape(description)}</p>'
                        +('<div class="home-nav-outcome-label">QUÉ PUEDES CONSULTAR</div>'+listing if listing else '')
                        +f'<div class="home-nav-status">{"En consulta" if active else "Disponible para explorar"}</div></article>')
                    st.button('Vista abierta' if active else ACTIONS.get(value,'Abrir vista')+' →',
                        key=f'{key_prefix}_{index}',use_container_width=True,type='primary' if active else 'secondary',
                        on_click=on_select,args=(value,))
