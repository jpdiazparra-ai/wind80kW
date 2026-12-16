"""Exact published values from the new project's Flujo semanal sheet."""
from datetime import datetime
from io import BytesIO
import json
import math
import re
import time
import zipfile
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
import pandas as pd
import requests
import streamlit as st

from project_sources import SOURCE_80, PROJECT_SOURCES

SOURCE=SOURCE_80
ROOT=SOURCE.split('?')[0]
NS={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
def read_sheets(content):
    with zipfile.ZipFile(BytesIO(content)) as book:
        strings = []
        if 'xl/sharedStrings.xml' in book.namelist():
            strings = [''.join(x.itertext()) for x in ET.fromstring(book.read('xl/sharedStrings.xml')).findall('s:si', NS)]
        relationships = {r.get('Id'): r.get('Target') for r in ET.fromstring(book.read('xl/_rels/workbook.xml.rels'))}
        sheets = {}
        for sheet in ET.fromstring(book.read('xl/workbook.xml')).findall('s:sheets/s:sheet', NS):
            target = relationships[sheet.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')]
            path = target.lstrip('/') if target.startswith('/') else 'xl/' + target
            cells = {}
            for c in ET.fromstring(book.read(path)).findall('s:sheetData/s:row/s:c', NS):
                v = c.find('s:v', NS)
                value = v.text if v is not None else None
                if c.get('t') == 's' and value is not None: value = strings[int(value)]
                elif c.get('t') == 'inlineStr': value = ''.join(c.find('s:is', NS).itertext())
                elif value is not None and c.get('t') not in ('str', 'e'):
                    value = float(value)
                cells[c.get('r')] = value
            sheets[sheet.get('name')] = cells
        return sheets



def parse_gantt_components(sheets):
    """Only activity rows, never phase subtotals; quantities keep their source unit."""
    cells=sheets.get('Gantt')
    if not cells:return [],['La publicación no contiene detalle de la hoja Gantt.']
    headers=[int(k[1:]) for k,v in cells.items() if re.fullmatch(r'A\d+',k) and v=='ID']
    if len(headers)!=1:return [],['No se encontró un único encabezado ID en Gantt.']
    header=headers[0]
    columns={str(v).strip().casefold():re.sub(r'\d','',k) for k,v in cells.items()
             if re.fullmatch(r'[A-Z]+'+str(header),k) and isinstance(v,str)}
    commercial_col=columns.get('costo comercial')
    # The commercial column was inserted before package/source/status in 30 kW.
    shifted=bool(commercial_col=='S')
    trailing={name:columns.get(label,chr(ord(default)+int(shifted))) for name,label,default in [
        ('package','paquete visor','S'),('source','fuente / referencia','T'),
        ('status','estado','U'),('notes','notas (forma de pago)','V'),('supplier','proveedor estimado','W')]}
    if cells.get('C'+str(header))!='Categoría' or cells.get('R'+str(header))!='Costo incluido US$':
        return [],['La estructura de categorías y costos del Gantt cambió; revisa sus encabezados.']
    def number(address):
        value=cells.get(address)
        return float(value) if isinstance(value,(int,float)) and math.isfinite(value) else None
    def date(value):
        return pd.to_datetime(value,unit='D',origin='1899-12-30').strftime('%Y-%m-%d') if value is not None else None
    weeks=[]
    for address,value in cells.items():
        match=re.fullmatch(r'([A-Z]+)'+str(header),address)
        if match and match[1] not in list('ABCDEFGHIJKLMNOPQRSTUVW') and isinstance(value,(int,float)):
            when=number(match[1]+str(header-1))
            if when is not None:weeks.append((int(value),match[1],date(when)))
    weeks.sort()
    activities=[];issues=[]
    for address,ident in cells.items():
        if not re.fullmatch(r'A\d+',address) or not isinstance(ident,str) or not re.fullmatch(r'[A-Z]+-[A-Z0-9]+',ident):continue
        row=address[1:]
        if number('Q'+row)!=1:continue
        text=lambda col:str(cells.get(col+row) or '').strip()
        numeric=lambda col:number(col+row)
        payments=[]
        for week,col,when in weeks:
            value=numeric(col)
            if value is None:issues.append(ident+': pago semanal sin importe guardado en '+col+row+'.')
            elif value!=0:payments.append({'week':week,'date':when,'amount':value})
        basis=text('K');quantity=numeric('L');cost=numeric('R')
        if cost is None:issues.append(ident+': costo incluido sin importe guardado.')
        if cost is not None and abs(sum(p['amount'] for p in payments)-cost)>.02:
            issues.append(ident+': los pagos semanales no concilian con el costo incluido.')
        activities.append(dict(id=ident,category=text('C'),phase=text('B'),label=text('D'),owner=text('E'),
            predecessors=text('F'),startWeek=numeric('G'),duration=numeric('H'),start=date(numeric('I')),
            end=date(numeric('J')),basis=basis,quantity=quantity,hh=quantity if basis.casefold()=='hh' else None,
            rate=numeric('M'),cost=numeric('N'),includedCost=cost,advance=numeric('O'),finalPayment=numeric('P'),
            package=text(trailing['package']),source=text(trailing['source']),status=text(trailing['status']),
            notes=text(trailing['notes']),supplier=text(trailing['supplier']),payments=payments,
            commercialCost=numeric(commercial_col) if commercial_col else None,
            commercialCostCell='Gantt!'+commercial_col+row if commercial_col else None))
    return activities,issues


def parse_purchase_details(sheets,activities):
    cells=sheets.get('Despiece de compras')
    if not cells:return [],['No se encontró la hoja Despiece de compras.']
    headers=[int(k[1:]) for k,v in cells.items() if re.fullmatch(r'A\d+',k) and v=='N.º']
    if len(headers)!=1 or cells.get('J'+str(headers[0]))!='Total US$':
        return [],['Revisa los encabezados de Despiece de compras.']
    by_id={a['id']:a for a in activities};rows=[];issues=[]
    for address,ident in cells.items():
        if not re.fullmatch(r'A\d+',address) or not isinstance(ident,str) or not re.fullmatch(r'D-\d+',ident):continue
        r=address[1:]
        def text(c):return str(cells.get(c+r) or '').strip()
        def number(c):
            v=cells.get(c+r)
            return float(v) if isinstance(v,(int,float)) and math.isfinite(v) else None
        quantity,price,total=number('G'),number('I'),number('J')
        if total is None:issues.append(ident+': total sin valor numérico guardado.')
        if all(v is not None for v in [quantity,price,total]) and abs(quantity*price-total)>.02:
            issues.append(ident+': cantidad × precio no coincide con el total publicado.')
        link=by_id.get(text('C'))
        rows.append(dict(id=ident,label=text('B'),activity=text('C'),package=text('D'),origin=text('E'),supplier=text('F'),
            quantity=quantity,unit=text('H'),price=price,total=total,leadWeeks=number('K'),source=text('L'),notes=text('M'),
            gantt=link))
    for address,label in cells.items():
        if re.fullmatch(r'B\d+',address) and label=='Total despiece de compras':
            declared=cells.get('J'+address[1:])
            if isinstance(declared,(int,float)) and abs(sum(r['total'] or 0 for r in rows)-declared)>.02:
                issues.append('Las líneas no concilian con Total despiece de compras.')
    return rows,issues


def parse_project_parameters(sheets):
    cells=sheets.get('Parámetros')
    if not cells:return None
    def val(c,r):return cells.get(c+str(r))
    def text(c,r):return str(val(c,r) or '').strip()
    def number(c,r):
        v=val(c,r)
        return float(v) if isinstance(v,(int,float)) and math.isfinite(v) else None
    general=[]
    for row in range(4,9):
        value=number('C',row)
        if value is None:continue
        label=text('A',row);kind='number';unit=''
        if 'fecha' in label.casefold():value=pd.to_datetime(value,unit='D',origin='1899-12-30').strftime('%Y-%m-%d');kind='date'
        elif 'contingencia' in label.casefold():kind='percent'
        elif 'tipo de cambio' in label.casefold():unit='CLP/USD'
        elif 'HH' in label:unit='CLP/HH'
        elif 'Semanas por mes' in label:unit='sem/mes'
        general.append(dict(label=label,value=value,kind=kind,unit=unit,note=text('D',row) if isinstance(val('D',row),str) else '',
            usdPerHH=number('D',row) if 'HH' in label else None,cell='C'+str(row)))
    materials=[]
    for row in range(11,20):
        if not text('A',row) or not text('B',row):continue
        materials.append(dict(code=text('A',row),material=text('B',row),usdKg=number('C',row),density=number('D',row),protection=text('E',row),process=text('F',row)))
    tariffs=[dict(label=text('A',r),usdMonth=number('C',r),clpMonth=number('D',r),reference=text('E',r)) for r in range(23,26) if text('A',r)]
    technical=[]
    for title_row,first,last in [(27,28,32),(34,35,38)]:
        entries=[dict(label=text('A',r),value=number('C',r),unit=text('D',r),cell='C'+str(r)) for r in range(first,last+1) if text('A',r) and number('C',r) is not None]
        if entries:technical.append(dict(title=text('A',title_row),rows=entries))
    return dict(general=general,materials=materials,tariffs=tariffs,technical=technical,
        rules=[text('A',r) for r in range(41,45) if text('A',r)],
        categories=[text('A',r) for r in range(49,62) if text('A',r)],
        statuses=[text('D',r) for r in range(49,62) if text('D',r)])


def parse_published_flow(content):
    sheets=read_sheets(content)
    cells=sheets.get('Flujo semanal')
    if cells is None:raise ValueError('No existe la hoja Flujo semanal en la publicación.')
    def col_index(address):
        v=0
        for c in re.sub(r'\d','',address):v=v*26+ord(c)-64
        return v
    def row_values(row):
        return sorted([(col_index(k),re.sub(r'\d','',k),v) for k,v in cells.items() if re.search(r'\d+$',k)[0]==str(row)],key=lambda x:x[0])
    headers=sorted(int(k[1:]) for k,v in cells.items() if re.fullmatch(r'A\d+',k) and v=='Categoría')
    if len(headers)!=2:raise ValueError('Se esperan las tablas semanal y mensual de Flujo semanal.')
    weekly_header,monthly_header=headers
    week_dates=[(col,pd.to_datetime(v,unit='D',origin='1899-12-30')) for index,col,v in row_values(weekly_header) if index>=4 and isinstance(v,(int,float))]
    month_dates=[]
    months={'ene':1,'feb':2,'mar':3,'abr':4,'may':5,'jun':6,'jul':7,'ago':8,'sep':9,'sept':9,'oct':10,'nov':11,'dic':12}
    for index,col,v in row_values(monthly_header):
        if index<3 or v is None:continue
        if isinstance(v,(int,float)):date=pd.to_datetime(v,unit='D',origin='1899-12-30').to_period('M').start_time
        else:
            match=re.fullmatch(r'([a-z]+)[- /](\d{2,4})',str(v).casefold().strip())
            if not match or match[1] not in months:raise ValueError('Mes publicado no reconocido: '+str(v))
            year=int(match[2]);year=year+2000 if year<100 else year
            date=pd.Timestamp(year,months[match[1]],1)
        month_dates.append((col,date))
    if not week_dates or not month_dates:raise ValueError('No se encontraron fechas semanales y mensuales.')
    def amount(address):
        v=cells.get(address)
        if v in (None,'','-','—'):return 0.
        if not isinstance(v,(int,float)) or not math.isfinite(v):raise ValueError('Importe no numérico en Flujo semanal!'+address)
        return float(v)
    def parse_block(header,dates):
        records=[];totals={};subtotal=None;published_total=None
        row=header+1
        while cells.get('A'+str(row)):
            name=str(cells['A'+str(row)]).strip();low=name.casefold()
            if low=='subtotal actividades':subtotal=amount('B'+str(row))
            elif low in ('total semanal con contingencia','total con contingencia'):published_total=amount('B'+str(row))
            elif low.startswith(('acumulado','total semanal clp')):pass
            else:
                totals[name]=amount('B'+str(row))
                records.extend({'category':name,'date':date,'amount':amount(col+str(row))} for col,date in dates)
            if low in ('total semanal con contingencia','total con contingencia'):break
            row+=1
        if subtotal is None or published_total is None:raise ValueError('Faltan subtotal y total con contingencia en el flujo.')
        return pd.DataFrame(records),totals,subtotal,published_total
    weekly,totals,base,total=parse_block(weekly_header,week_dates)
    monthly,mtotals,mbase,mtotal=parse_block(monthly_header,month_dates)
    issues=[]
    for name,declared in totals.items():
        w=weekly.loc[weekly.category.eq(name),'amount'].sum();m=monthly.loc[monthly.category.eq(name),'amount'].sum()
        if max(abs(w-declared),abs(m-declared),abs(mtotals.get(name,float('inf'))-declared))>.02:issues.append(name+': los valores semanales, mensuales y total no coinciden.')
    if abs(base-mbase)>.02 or abs(total-mtotal)>.02:issues.append('Los subtotales publicados de ambas tablas difieren.')
    if abs(sum(v for k,v in totals.items() if k!='Contingencia')-base)>.02:issues.append('Las categorías no concilian con Subtotal actividades.')
    if abs(sum(totals.values())-total)>.02:issues.append('Las categorías y contingencia no concilian con Total con contingencia.')
    activities,detail_issues=parse_gantt_components(sheets)
    if activities:
        for category,value in totals.items():
            if category.casefold()=='contingencia':continue
            components=[a for a in activities if a['category']==category]
            if abs(sum(a['includedCost'] or 0 for a in components)-value)>.02:
                detail_issues.append(category+': el costo de sus actividades Gantt no coincide con Flujo semanal.')
    purchases,purchase_issues=parse_purchase_details(sheets,activities)
    return {'weekly':weekly,'monthly':monthly,'totals':totals,'base':base,'total':total,'issues':issues,
            'activities':activities,'detail_issues':detail_issues,'purchases':purchases,'purchase_issues':purchase_issues,
            'parameters':parse_project_parameters(sheets)}


@st.cache_data(ttl=60,max_entries=4,show_spinner=False)
def load_project_flow(refresh_nonce=0,source=SOURCE):
    if source not in PROJECT_SOURCES.values():raise ValueError('Fuente de proyecto no reconocida.')
    root=source.split('?')[0]
    headers={'Cache-Control':'no-cache','Pragma':'no-cache'}
    response=requests.get(root+'html',headers=headers,timeout=(10,40));response.raise_for_status()
    gids=[]
    for name,gid in re.findall(r'items\.push\(\{\s*name:\s*("(?:\\.|[^"\\])*")[^}]*?\bgid:\s*"(-?\d+)"',response.text,re.S):
        name=json.loads(re.sub(r'\\x([0-9a-fA-F]{2})',lambda m:r'\u00'+m[1],name))
        if name.casefold().strip()=='flujo semanal':gids.append(gid)
    if len(set(gids))!=1:raise ValueError('No se encontró una única pestaña Flujo semanal en el enlace indicado.')
    response=requests.get(root,params={'output':'xlsx','_cb':str(refresh_nonce)+'_'+str(time.time_ns())},headers=headers,timeout=(10,60));response.raise_for_status()
    result=parse_published_flow(response.content)
    result.update(capacity_kw=80 if source==SOURCE_80 else 30,url=root+'?output=csv&gid='+gids[0],source=source,fetched=datetime.now(ZoneInfo('America/Santiago')).strftime('%d-%m-%Y %H:%M:%S'))
    return result
