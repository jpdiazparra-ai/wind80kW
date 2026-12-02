"""Independent capital calendar: only Costos B/AJ/AM/AP from the published URL."""
from datetime import datetime
from io import BytesIO
import json
import math
import re
import time
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import streamlit as st

SOURCE = 'https://docs.google.com/spreadsheets/d/e/2PACX-1vQOSK1DE0sEuK5Cl-bIahOjtdP6qsBobzqSlekorQCY9gRpwhRDzHYxh9c-Q-mKoQ/pubhtml'
COLS = {'B':(1,'Hito objetivo'),'AJ':(35,'Fecha FC / desembolso'),
        'AM':(38,'Incluir en caja'),'AP':(41,'Caja programada CLP')}
MONTHS={'ene':'01','feb':'02','mar':'03','abr':'04','may':'05','jun':'06',
        'jul':'07','ago':'08','sep':'09','sept':'09','oct':'10','nov':'11','dic':'12'}


def clp_value(value):
    if value is None or pd.isna(value):
        return np.nan
    if isinstance(value,(int,float,np.number)):
        if not math.isfinite(value):
            raise ValueError('AP contiene un número no finito.')
        return float(value)
    text=str(value).strip().replace('\u00a0','').replace(' ','').replace('$','')
    if text in ('','—','–','-'):
        return np.nan
    negative=text.startswith('(') and text.endswith(')')
    text=text.strip('()')
    if not re.fullmatch(r'[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?',text):
        raise ValueError('AP contiene un importe CLP inválido: '+str(value))
    result=float(text.replace('.','').replace(',','.'))
    return -result if negative else result


def parse_costos(raw):
    if len(raw)<5 or raw.shape[1]<42:
        raise ValueError('Costos no contiene las columnas B, AJ, AM y AP esperadas.')
    for letter,(index,label) in COLS.items():
        if str(raw.iloc[4,index]).strip().casefold()!=label.casefold():
            raise ValueError('La columna '+letter+' de Costos debe ser '+label+'.')
    values=raw.iloc[5:].copy()
    def column(index):
        return values.iloc[:,index].fillna('').astype(str).str.strip()
    frame=pd.DataFrame({'ID actividad':column(0),'B · Hito objetivo':column(1),
        'Capas del Archivo':column(2),'Sistema':column(3),'Paquete / línea':column(4),
        'Concepto / cuota':column(5),'Fecha FC / desembolso':column(35),
        'AM · Incluir en caja':column(38),'Validación del saldo':column(39),
        'AP · Caja programada CLP · origen':values.iloc[:,41].map(clp_value),
        'Fila Costos':values.index.to_numpy()+1})
    def translated(text):
        for key,value in MONTHS.items():
            text=re.sub(rf'(?<=-){key}(?=-)',value,text,flags=re.I)
        return text
    frame['_date']=pd.to_datetime(frame['Fecha FC / desembolso'].map(translated),format='mixed',dayfirst=True,errors='coerce')
    frame['_month']=frame['_date'].dt.to_period('M').dt.to_timestamp()
    # A physical row is a cash row: duplicate IDs are not joined or collapsed.
    return frame.reset_index(drop=True)


@st.cache_data(ttl=15,show_spinner=False,max_entries=4)
def load_direct_costos(refresh_nonce=0,source_url=SOURCE):
    parsed=urlsplit(source_url)
    root=parsed.path.rstrip('/')
    if root.endswith('/pubhtml'):
        root=root[:-4]
    if parsed.hostname!='docs.google.com' or not re.fullmatch(r'/spreadsheets/d/e/[^/]+/pub',root):
        raise ValueError('Se necesita el enlace publicado de Google Sheets.')
    base=urlunsplit((parsed.scheme,parsed.netloc,root,'',''))
    headers={'Cache-Control':'no-cache','Pragma':'no-cache'}
    response=requests.get(base+'html',headers=headers,timeout=(10,40));response.raise_for_status()
    tabs=[]
    for name,gid in re.findall(r'items\.push\(\{\s*name:\s*("(?:\\.|[^"\\])*")[^}]*?\bgid:\s*"(-?\d+)"',response.text,re.S):
        name=json.loads(re.sub(r'\\x([0-9a-fA-F]{2})',lambda match:r'\u00'+match.group(1),name))
        if name.strip().casefold()=='costos':tabs.append(gid)
    if len(set(tabs))!=1:
        raise ValueError('La publicación debe contener una única pestaña llamada Costos.')
    response=requests.get(base,params={'output':'csv','gid':tabs[0],'_cb':str(refresh_nonce)+'_'+str(time.time_ns())},headers=headers,timeout=(10,40));response.raise_for_status()
    raw=pd.read_csv(BytesIO(response.content),header=None,dtype=str,keep_default_na=False)
    result=parse_costos(raw)
    result.attrs.update(source_url=source_url,costos_csv=base+'?output=csv&gid='+tabs[0],
        fetched_at=datetime.now(ZoneInfo('America/Santiago')).strftime('%d-%m-%Y %H:%M:%S'))
    return result


def select_direct_cash(source,turbine,currency='USD',fx=980.):
    if currency not in ('CLP','USD') or not math.isfinite(fx) or fx<=0:
        raise ValueError('Moneda o tipo de cambio inválido.')
    include=source['AM · Incluir en caja'].str.strip().str.casefold().isin(['sí','si'])
    if turbine!='Ambas turbinas':
        if turbine not in ('10 kW','80 kW'):
            raise ValueError('Selecciona 10 kW, 80 kW o ambas turbinas.')
        capacity=80 if turbine=='80 kW' else 10
        include &= source['B · Hito objetivo'].str.contains(rf'(?<![\d.,]){capacity}\s*k\s*w\b',case=False,regex=True,na=False)
    rows=source.loc[include].copy()
    rows['Caja programada CLP']=rows['AP · Caja programada CLP · origen']/(fx if currency=='USD' else 1.)
    validated=rows['Validación del saldo'].str.strip().str.casefold().eq('validado')
    rows['Pendiente validado CLP']=rows['Caja programada CLP'].where(validated)
    rows['Referencia por validar CLP']=rows['Caja programada CLP'].where(~validated)
    rows['Saldo pendiente CLP']=np.nan
    rows['Alerta caja']=''
    rows.attrs.update(calendar_basis='AP',direct_costos=True,currency=currency,fx=fx)
    return rows.reset_index(drop=True)


def direct_monthly(rows):
    valid=rows['_month'].notna() & rows['Caja programada CLP'].notna()
    return rows.loc[valid].groupby('_month')[['Pendiente validado CLP','Referencia por validar CLP']].sum(min_count=1).reset_index()
