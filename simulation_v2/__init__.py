"""Embedded snapshot of PILOTOS_ANA_WANT, including its complete simulation UI."""
from functools import lru_cache
from pathlib import Path


class SimulationComplete(Exception):
    """End this workspace without stopping the host Streamlit application."""


@lru_cache(maxsize=1)
def _program(source_text):
    source = Path(__file__).with_name('app.py')
    return compile(source_text, str(source), 'exec')


def render():
    import streamlit as st

    before = set(st.session_state)
    saved = st.session_state.get('_simulation_v2_saved', {})
    for key, value in saved.items():
        if key not in st.session_state:
            st.session_state[key] = value
    source = Path(__file__).with_name('app.py')
    namespace = {
        '__name__': 'simulation_v2.app',
        '__file__': str(source),
        '__package__': 'simulation_v2',
    }
    try:
        exec(_program(source.read_text()), namespace)
    except SimulationComplete:
        pass
    owned = (set(st.session_state) - before) | set(saved)
    st.session_state['_simulation_v2_saved'] = {
        key: st.session_state[key] for key in owned if key in st.session_state
        and key != '_simulation_v2_saved'
    }
