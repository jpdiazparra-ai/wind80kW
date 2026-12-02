"""Render the calendar from its own Costos connection, independently of Plan."""
import pandas as pd
import streamlit as st

from capital_calendar_source import load_direct_costos,select_direct_cash,direct_monthly,SOURCE
from calendar_html import render_calendar_html
from capital_risk_view import render_capital_risk
from display_currency import currency_code,exchange_rate

TURBINES=['Ambas turbinas','10 kW','80 kW']


def clp_text(value):
    return 'Sin informar' if pd.isna(value) else r'\$'+f'{value:,.0f}'.replace(',','.')+' CLP'


def render_direct_calendar(refresh_nonce=0):
    from project_flow_view import render_project_flow
    current, additional = st.tabs(['Calendario actual · Costos', 'Flujos del proyecto · mensual y semanal'])
    with current:
        _render_current_calendar(refresh_nonce)
    with additional:
        render_project_flow(refresh_nonce)
    return current


def _render_current_calendar(refresh_nonce=0):
    with st.container(border=True,key='option4_analysis_calendar'):
        st.subheader('Calendario de desembolsos')
        st.caption('Conexión directa con Costos · B: turbina · AM: inclusión · AP: importe · AJ: mes.')
        key='option4_capital_calendar_turbine'
        if st.session_state.get(key) not in TURBINES:st.session_state[key]=TURBINES[0]
        def keep_choice():
            value=st.session_state.get(key)
            if isinstance(value,list):value=value[0] if value else None
            st.session_state[key]=value if value in TURBINES else TURBINES[0]
        with st.container(key='capital_calendar_selector'):
            turbine=st.segmented_control('Turbina del calendario',TURBINES,key=key,selection_mode='single',on_change=keep_choice,width='stretch') or TURBINES[0]
        try:
            with st.spinner('Leyendo únicamente la pestaña Costos…'):
                source=load_direct_costos(refresh_nonce)
            rate=exchange_rate()
            rows=select_direct_cash(source,turbine,'USD',rate)
        except Exception as exc:
            st.error('No se pudo cargar el calendario directo de Costos: '+str(exc));return
        if rows.empty:
            st.info('No hay filas de Costos con AM = Sí para '+turbine+'.');return
        original=rows['AP · Caja programada CLP · origen']
        total=original.sum(min_count=1)
        dated=original.where(rows['_month'].notna()).sum(min_count=1)
        undated=original.where(rows['_month'].isna()).sum(min_count=1)
        st.caption('Costos · AP con AM = Sí: '+clp_text(total)+' · Con fecha AJ: '+clp_text(dated)+' · Sin fecha AJ: '+clp_text(undated)+'. Gráfico en USD · Tipo de cambio: '+clp_text(rate)+' por USD.')
        st.caption('Consulta directa: '+source.attrs.get('fetched_at','')+' · '+str(len(rows))+' filas incluidas · '+turbine+'.')
        monthly=direct_monthly(rows)
        criteria=[
            'Única fuente: pestaña Costos del enlace publicado. El calendario no utiliza importes, fechas, hitos ni relaciones de Plan.',
            'Selección: B · Hito objetivo contiene la potencia elegida y AM · Incluir en caja es Sí. Para ambas turbinas se suman las filas con AM = Sí.',
            'Importe: AP · Caja programada CLP, sin sumar AQ, saldo pendiente, presupuesto ni multiplicadores de cantidad.',
            'Mes: AJ · Fecha FC / desembolso. Cada fecha conserva su mes y año. Sin fecha AJ el importe queda fuera del gráfico.',
            'Conversión única: AP en CLP dividido por el tipo de cambio CLP/USD del tablero. AN solo clasifica ese mismo AP como validado o por validar.',
        ]
        render_calendar_html(monthly,cash=rows,currency='USD',turbine=turbine,criteria=criteria)
        # Simulation amounts follow the dashboard currency, from the same original
        # CLP rows; they never reuse already-converted chart amounts.
        risk_rows=select_direct_cash(source,turbine,currency_code(),rate)
        render_capital_risk(risk_rows,turbine)
        with st.expander('Calendario mensual · selección activa'):
            st.dataframe(monthly.rename(columns={'_month':'Mes','Pendiente validado CLP':'AP validado · USD','Referencia por validar CLP':'AP por validar · USD'}),hide_index=True,use_container_width=True)
            audit=rows[['Fila Costos','ID actividad','B · Hito objetivo','AM · Incluir en caja','Fecha FC / desembolso','AP · Caja programada CLP · origen']].copy()
            audit=audit.rename(columns={'AP · Caja programada CLP · origen':'AP · Caja programada CLP'})
            st.caption('Total directo AP · '+clp_text(total)+' · Meses con fecha AJ: '+clp_text(dated)+'.')
            st.link_button('Abrir Costos del enlace publicado',source.attrs.get('costos_csv',SOURCE))
            st.download_button('Descargar filas utilizadas · B, AM y AP · CLP',audit.to_csv(index=False,sep=';',decimal=',',float_format='%.2f').encode('utf-8-sig'),file_name='conciliacion_AP_AM_'+turbine.replace(' ','_')+'_CLP.csv',mime='text/csv',key='capital_calendar_ap_audit_csv',on_click='ignore')
