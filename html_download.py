"""Shared HTML export styling for embedded and native report controls."""
from pathlib import Path
import streamlit as st


def download_css():
    return Path(__file__).with_name('assets').joinpath('html_download.css').read_text()


def style_html_export(document):
    from minimal_theme import minimal_html
    return minimal_html(document.replace('</head>','<style data-html-download-style>'+download_css()+'</style></head>',1))


def html_download_button(data, *, file_name, key, help=None, label='↓ Descargar vista HTML'):
    st.html('<style>'+download_css()+'</style>')
    with st.container(key='html_export_'+key):
        return st.download_button(label,data,file_name=file_name,mime='text/html',key=key,
                                  on_click='ignore',help=help)
