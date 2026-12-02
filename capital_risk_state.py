"""Retain submitted method inputs independently of Streamlit widget cleanup."""
import streamlit as st

KEY = 'capital_risk_applied_inputs'


def applied_inputs(method):
    return st.session_state.get(KEY, {}).get(method, {})


def save_inputs(method, **inputs):
    values = dict(st.session_state.get(KEY, {}))
    values[method] = inputs
    st.session_state[KEY] = values
