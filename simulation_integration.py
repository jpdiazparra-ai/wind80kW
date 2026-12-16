"""Version selector for Block 2 / sub-block 2."""
import streamlit as st
import streamlit.components.v1 as components

VERSIONS = ('Versión 1 · Caso de inversión actual', 'Versión 2 · Simulación completa')


def _version_changed():
    st.session_state['_subblock5_scroll_to_content'] = True


def _focus_case_content(simulation):
    # Run after the selected view is rendered. Its component can restore its
    # own scroll position while loading, so wait for that document first.
    components.html('''<script>
        const root = window.parent;
        let attempts = 0;
        function focusContent() {
            const heading = root.document.getElementById('subblock5-title');
            const main = root.document.querySelector('[data-testid="stMain"]');
            if (!heading || !main) return;
            const frame = root.document.querySelector('iframe[title*="vawt_interactive_dashboard"]');
            let ready = !SIMULATION;
            try {
                ready ||= !!frame?.contentDocument?.querySelector('#view')
                    ?.contentDocument?.querySelector('#step-1 svg');
            } catch (_) {}
            if (!ready && attempts++ < 50) {
                setTimeout(focusContent, 100);
                return;
            }
            root.requestAnimationFrame(() => root.requestAnimationFrame(() => {
                main.scrollTo({
                    top: main.scrollTop + heading.getBoundingClientRect().top
                        - main.getBoundingClientRect().top - 72,
                    behavior: 'auto'
                });
            }));
        }
        setTimeout(focusContent, 150);
    </script>'''.replace('SIMULATION', 'true' if simulation else 'false'), height=0)


def render_versioned_valuation80(refresh_nonce, render_current):
    st.html('<style>#subblock5-title{scroll-margin-top:72px}</style>')
    st.header('Caso de Inversión · 80 kW', anchor='subblock5-title')
    version = st.radio(
        'Versión del análisis de 80 kW', VERSIONS,
        horizontal=True, key='subblock5_version', on_change=_version_changed,
    )
    focus_content = st.session_state.pop('_subblock5_scroll_to_content', False)
    if version == VERSIONS[0]:
        render_current(refresh_nonce, show_header=False)
        if focus_content:
            _focus_case_content(simulation=False)
        return
    st.caption(
        'PILOTOS ANA WANT · Simulación completa: configuración, potencia y giro, '
        'pala, límites de diseño, modelo 3D y costos de la turbina.'
    )
    from simulation_v2 import render
    with st.container(key='simulation_v2'):
        render()
    if focus_content:
        _focus_case_content(simulation=True)
