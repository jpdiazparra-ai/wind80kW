"""Sixteen-page engineering report with narrative, schedule and procurement analysis."""
from datetime import datetime
from html import escape
from io import BytesIO
from pathlib import Path
import math
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import reportlab
from project_gantt_view import gantt_activities
from project_sources import project_capacity,project_label,project_code
from project_procurement import procurement_summary
from project_report_style import COMPANY,INK,SECONDARY as BLUE,ACCENT as GREEN,MUTED as GRAY,LINE,PALE,PAPER,BAND,category_color
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape,A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle

MONTHS=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic']

def num(v,decimals=2):
    if v is None or not math.isfinite(float(v)):return 'Sin dato'
    return f'{float(v):,.{decimals}f}'.replace(',','_').replace('.',',').replace('_','.')
def money(v):return 'Sin dato' if v is None or not math.isfinite(float(v)) else 'US$ '+num(v)
def when(v):
    if v is None or pd.isna(v):return 'Sin fecha'
    return pd.Timestamp(v).strftime('%d-%m-%Y')
def month(v):
    d=pd.Timestamp(v);return MONTHS[d.month-1]+' '+str(d.year)
def safe(v):return 'Sin dato' if v is None else str(v).replace('→','a')
def finite(v):return isinstance(v,(int,float)) and math.isfinite(v)

def prepare_report(data,states):
    state=states.get('flow') or {};weekly=data['weekly'].copy()
    funding=data.get('funding');rate=float((funding or {}).get('rate',0.)) if state.get('include',True) else 0.
    if not state.get('include',True):weekly=weekly[~weekly.category.str.casefold().eq('contingencia')]
    focus=state.get('focus')
    if focus:
        weekly=weekly[weekly.category.eq(focus)].copy()
        if funding and focus.strip().casefold()!='contingencia' and rate:
            extra=weekly.copy();extra['category']='Contingencia';extra['amount']*=rate
            weekly=pd.concat([weekly,extra],ignore_index=True)
    from project_release_plan import build_release_plan
    releases=build_release_plan(data) if state.get('release') else None
    release_dates={date:t['releaseDate'] for t in (releases or {}).get('transfers',[]) for date in t['dates']}
    period=state.get('period');mode=state.get('mode','weekly');cumulative=bool(state.get('cumulative'))
    def matches(value):
        if not period:return True
        key=release_dates.get(pd.Timestamp(value).strftime('%Y-%m-%d')) if releases else pd.Timestamp(value).strftime('%Y-%m-01' if mode=='monthly' else '%Y-%m-%d')
        if key is None:return False
        return key<=period if cumulative else key==period
    weekly=weekly[weekly.date.map(matches)].copy()
    monthly=weekly.assign(date=weekly.date.dt.to_period('M').dt.to_timestamp()).groupby(['date','category'],as_index=False).amount.sum()
    categories=weekly.groupby('category').amount.sum().sort_values(ascending=False);categories=categories[categories>0]
    if funding and str(focus).strip().casefold()!='contingencia':
        categories=categories[categories.index.str.strip().str.casefold()!='contingencia']*(1+rate)
        categories=categories.sort_values(ascending=False)
    activities=[]
    for a in data.get('activities',[]):
        if focus and a['category']!=focus:continue
        payments=[p for p in a.get('payments',[]) if matches(p['date'])]
        value=sum(p['amount'] for p in payments)
        if value>0:activities.append({**a,'selectedBasePayment':value,'selectedReserve':value*rate,'selectedPayment':value*(1+rate),
            'reportPlannedCost':None if a.get('includedCost') is None else a['includedCost']*(1+rate)})
    activities.sort(key=lambda a:a['selectedPayment'],reverse=True)
    ps=states.get('purchases') or {};purchases=[];q=str(ps.get('search','')).strip().casefold()
    for r in data.get('purchases',[]):
        if any(ps.get(k) and r.get(k)!=ps[k] for k in ['supplier','origin','package']):continue
        if q and q not in ' '.join(safe(r.get(k,'')) for k in ['id','label','activity','supplier','package']).casefold():continue
        purchases.append(r)
    if ps.get('sort')=='id':purchases.sort(key=lambda r:r['id'])
    elif ps.get('sort')=='lead':purchases.sort(key=lambda r:r.get('leadWeeks') if r.get('leadWeeks') is not None else -1,reverse=True)
    else:purchases.sort(key=lambda r:r.get('total') if r.get('total') is not None else -1,reverse=True)
    label=('Acumulado hasta ' if cumulative else '')+(month(period) if mode=='monthly' else when(period)) if period else 'Horizonte completo'
    if releases:label=('Liberación anticipada · '+str(releases['count'])+' transferencias'+(' · '+when(period) if period else ' · horizonte completo'))
    label+=' · '+(focus or 'Todas las categorías')+' · '+('con contingencia' if state.get('include',True) else 'sin contingencia')
    return dict(weekly=weekly,monthly=monthly,categories=categories,activities=activities,purchases=purchases,
        scope=label,base=float(weekly.amount.sum()),states=states,funding=funding,contingencyRate=rate,releasePlan=releases)

class Report:
    base_pages=16
    company=COMPANY
    project_code='V80'
    def __init__(self,fetched):
        fonts=Path(reportlab.__file__).parent/'fonts'
        for name,file in [('Tech','Vera.ttf'),('TechBold','VeraBd.ttf')]:
            if name not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(name,str(fonts/file)))
        self.buffer=BytesIO();self.w,self.h=landscape(A4);self.c=canvas.Canvas(self.buffer,pagesize=(self.w,self.h),pageCompression=1)
        self.c.setTitle(COMPANY+' · Informe técnico de flujo de caja · Proyecto V80 · 16 páginas');self.c.setAuthor(COMPANY);self.fetched=fetched;self.page_number=0
    def text(self,x,y,text,size=9,color=INK,bold=False):
        self.c.setFillColor(colors.HexColor(color));self.c.setFont('TechBold' if bold else 'Tech',size);self.c.drawString(x,y,safe(text))
    def right(self,x,y,text,size=9,color=INK,bold=False):
        self.c.setFillColor(colors.HexColor(color));self.c.setFont('TechBold' if bold else 'Tech',size);self.c.drawRightString(x,y,safe(text))
    def rect(self,x,y,w,h,fill):self.c.setFillColor(colors.HexColor(fill));self.c.rect(x,y,w,h,fill=1,stroke=0)
    def rule(self,x,y,w,color=LINE):self.c.setStrokeColor(colors.HexColor(color));self.c.setLineWidth(.6);self.c.line(x,y,x+w,y)
    def para(self,x,y,w,text,size=9,color=GRAY):
        p=Paragraph(escape(safe(text)).replace('\n','<br/>'),ParagraphStyle('body',fontName='Tech',fontSize=size,leading=size*1.55,textColor=colors.HexColor(color)))
        _,h=p.wrap(w,1000);p.drawOn(self.c,x,y-h);return y-h
    def page(self,title,subtitle):
        self.rect(0,0,self.w,self.h,PAPER);self.page_number+=1;self.c.bookmarkPage('page'+str(self.page_number));self.c.addOutlineEntry(title,'page'+str(self.page_number),level=0);self.rect(0,self.h-5,self.w,5,GREEN)
        self.text(32,self.h-30,self.company+'  /  INGENIERÍA Y PLANIFICACIÓN  /  '+self.project_code,8,GRAY,True)
        self.right(self.w-32,self.h-30,f'REGISTRO TÉCNICO · {self.page_number:02d}',8,GRAY)
        self.text(32,self.h-61,title,23,INK,True);self.para(32,self.h-73,self.w-64,subtitle,8)
        self.rule(32,self.h-105,self.w-64)
        return self.h-127
    def end(self):
        self.rule(32,34,self.w-64);self.text(32,20,'CORTE PUBLICADO: '+self.fetched,7,GRAY)
        self.right(self.w-32,20,f'FLUJO DE CAJA · {self.project_code}  |  {self.page_number:02d} / {self.base_pages}',7,GRAY)
        self.c.showPage()
    def kpis(self,y,cards):
        width=(self.w-64)/len(cards)
        for i,(label,value,note) in enumerate(cards):
            x=32+i*width;self.rect(x,y-66,width-8,66,PALE);self.text(x+12,y-15,label.upper(),7,GRAY,True);self.text(x+12,y-37,value,18,INK,True);self.para(x+12,y-45,width-28,note,7)
        return y-86
    def table(self,x,y,width,headers,rows,ratios=None,align=None,rowh=16,font=8,rowcolors=None):
        ratios=ratios or [1]*len(headers);widths=[width*v/sum(ratios) for v in ratios];self.rect(x,y-22,width,22,PALE)
        for i,h in enumerate(headers):self.text(x+sum(widths[:i])+6,y-14,h,7,GRAY,True)
        y-=22
        for n,row in enumerate(rows):
            if n%2:self.rect(x,y-rowh,width,rowh,BAND)
            if rowcolors:self.rect(x,y-rowh,3,rowh,rowcolors[n])
            for i,value in enumerate(row):
                text=safe(value);limit=widths[i]-12
                while text and pdfmetrics.stringWidth(text,'Tech',font)>limit:text=text[:-2]+'…' if not text.endswith('…') else text[:-2]+'…'
                pos=x+sum(widths[:i]);(self.right if align and i in align else self.text)(pos+widths[i]-6 if align and i in align else pos+6,y-rowh+5,text,font)
            self.rule(x,y-rowh,width,LINE);y-=rowh
        return y
    def chart(self,x,y,w,h,series,cumulative=True,cash_role='gasto'):
        """Stacked source payments and cumulative line, with independent scales."""
        if series.empty:self.para(x,y+h,w,'No hay importes para los filtros capturados.');return
        pivot=series.pivot_table(index='date',columns='category',values='amount',aggfunc='sum',fill_value=0).sort_index();totals=pivot.sum(axis=1)
        left=x+45;bottom=y+62;cw=w-90;ch=h-82;vmax=max(float(totals.max())*1.1,1);running=totals.cumsum();amax=max(float(running.max())*1.06,1)
        for i in range(5):
            gy=bottom+i*ch/4;self.rule(left,gy,cw);self.right(left-7,gy-3,num(vmax*i/4/1000,1)+' mil',7,GRAY)
            if cumulative:self.text(left+cw+6,gy-3,num(amax*i/4/1000,1)+' mil',7,GRAY)
        bw=cw/len(pivot);points=[]
        for j,(date,row) in enumerate(pivot.iterrows()):
            pos=0
            for k,value in enumerate(row):
                bh=float(value)/vmax*ch;self.rect(left+j*bw+bw*.14,bottom+pos,bw*.72,bh,category_color(row.index[k]));pos+=bh
            points.append((left+(j+.5)*bw,bottom+float(running.iloc[j])/amax*ch))
            if j%max(1,math.ceil(len(pivot)/12))==0 or j==len(pivot)-1:
                self.c.saveState();self.c.translate(left+(j+.5)*bw,bottom-8);self.c.rotate(38);self.text(-29,-5,pd.Timestamp(date).strftime('%d/%m/%y'),7,GRAY);self.c.restoreState()
        if cumulative:
            self.c.setStrokeColor(colors.HexColor(INK));self.c.setLineWidth(1.7);p=self.c.beginPath()
            for i,(px,py) in enumerate(points):(p.moveTo if i==0 else p.lineTo)(px,py)
            self.c.drawPath(p)
        for i,name in enumerate(pivot.columns):
            lx=x+(i%7)*w/7;ly=y+9+(1-i//7)*11
            if i>=14:break
            self.rect(lx,ly,5,5,category_color(name))
            label=safe(name)
            while pdfmetrics.stringWidth(label,'Tech',6)>w/7-13:label=label[:-2]+'…' if not label.endswith('…') else label[:-2]+'…'
            self.text(lx+9,ly,label,6,GRAY)
        self.text(left,y+h-9,('BARRAS: APORTES DE CAPITAL  /  LÍNEA: CAPITAL INGRESADO ACUMULADO' if cash_role=='inyeccion' else 'BARRAS: GASTO PREVISTO DEL PERÍODO'+('  /  LÍNEA: GASTO ACUMULADO' if cumulative else '')),7,GRAY)
    def heatmap(self,x,y,w,h,xvals,yvals,z):
        if not len(xvals) or not len(yvals):return
        a=np.asarray(z,float);lo=float(a.min());hi=float(a.max());cw=(w-76)/len(xvals);ch=(h-45)/len(yvals)
        for i,row in enumerate(a):
            for j,value in enumerate(row):
                t=(value-lo)/(hi-lo) if hi>lo else 0;col=colors.linearlyInterpolatedColor(colors.HexColor(PALE),colors.HexColor(INK),0,1,t)
                self.c.setFillColor(col);self.c.rect(x+48+j*cw,y+25+i*ch,cw,ch,fill=1,stroke=0)
                if len(xvals)<=10:self.text(x+51+j*cw,y+25+i*ch+ch/2-3,num(value/1000,1),7,'#ffffff' if t>.55 else INK)
        for j,v in enumerate(xvals):self.text(x+48+j*cw,y+11,safe(v),7,GRAY)
        for i,v in enumerate(yvals):self.right(x+40,y+25+i*ch+ch/2-3,safe(v),7,GRAY)
    def gantt(self,x,y,w,h,activities):
        valid=[a for a in activities if a.get('dated')]
        if not valid:self.para(x,y+h,w,'No hay actividades con fechas válidas en los filtros del Gantt.');return
        groups={}
        for a in valid:groups.setdefault(a.get('category') or 'Sin categoría',[]).append(a)
        groups=sorted(groups.items(),key=lambda pair:min(a['start'] for a in pair[1]))
        start=min(pd.Timestamp(a['start']) for a in valid)-pd.Timedelta(days=5);end=max(pd.Timestamp(a['end']) for a in valid)+pd.Timedelta(days=8)
        left=x+179;right=x+w-10;bottom=y+40;top=y+h-18;span=max((end-start).total_seconds(),86400)
        xx=lambda d:left+(pd.Timestamp(d)-start).total_seconds()/span*(right-left)
        ticks=pd.date_range(start.to_period('M').start_time,end,freq='MS')
        for d in ticks:
            if d<start:continue
            pos=xx(d);self.c.setStrokeColor(colors.HexColor(LINE));self.c.setLineWidth(.5);self.c.line(pos,bottom,pos,top)
            self.text(pos+2,top+7,month(d),6.5,GRAY)
        rh=(top-bottom)/max(len(groups),1)
        for i,(name,items) in enumerate(groups):
            yy=top-(i+1)*rh+rh*.2;first=min(a['start'] for a in items);last=max(a['end'] for a in items)
            self.text(x,yy+rh*.25,name[:29],7.8,INK,True);self.right(left-8,yy+rh*.25,str(len(items)),7,GRAY)
            band=colors.linearlyInterpolatedColor(colors.HexColor(category_color(name)),colors.white,0,1,.82)
            self.rect(xx(first),yy,max(3,xx(pd.Timestamp(last)+pd.Timedelta(days=1))-xx(first)),rh*.62,band.hexval())
            for a in items:
                if a.get('milestone'):
                    mx=xx(a['end']);my=yy+rh*.3;self.c.setFillColor(colors.HexColor(category_color(name)));path=self.c.beginPath();path.moveTo(mx,my+3);path.lineTo(mx+3,my);path.lineTo(mx,my-3);path.lineTo(mx-3,my);path.close();self.c.drawPath(path,fill=1,stroke=0)
                else:self.rect(xx(a['start']),yy+rh*.22,max(2,xx(pd.Timestamp(a['end'])+pd.Timedelta(days=1))-xx(a['start'])),max(2,rh*.12),category_color(name))
            self.rule(x,yy-3,w,LINE)
        self.text(x,y+12,'CATEGORÍA / N° ACTIVIDADES · BANDA: INTERVALO TOTAL · TRAZOS: ACTIVIDADES · ROMBO: HITO AL TÉRMINO',6.5,GRAY)

    def finish(self):
        if self.page_number!=self.base_pages:raise ValueError('El informe técnico requiere exactamente '+str(self.base_pages)+' páginas.')
        self.c.save();return self.buffer.getvalue()

def build_project_pdf(data,states,monte,bundle,currency='USD',fx=980.,*,_report_factory=None):
    if currency not in ('USD','CLP') or not math.isfinite(fx) or fx<=0:raise ValueError('Moneda o tipo de cambio inválido para el informe.')
    from project_funding_plan import build_funding_plan
    from project_execution_schedule import reprogram_execution
    data=reprogram_execution(data)
    data=build_funding_plan(data,monte,currency,fx)
    model=prepare_report(data,states);w=model['weekly'];m=model['monthly'];cat=model['categories'];acts=model['activities'];purchases=model['purchases'];r=monte['result'];factor=1 if currency=='USD' else 1/fx
    report=(_report_factory or Report)(data.get('fetched','Sin fecha de consulta'));R=report;W=R.w-64;weekly=w.groupby('date').amount.sum().sort_index();monthly=m.groupby('date').amount.sum().sort_index();total=model['base'];proposal=r['proposed']*factor;reserve=r['reserve']*factor
    capacity_kw=project_capacity(data);capacity_label=project_label(capacity_kw);R.project_code='V'+project_code(capacity_kw)
    if hasattr(R.c,'setTitle'):R.c.setTitle(COMPANY+' · Informe técnico de flujo de caja · Proyecto '+R.project_code+' · 16 páginas')
    if hasattr(R,'deck'):R.deck.core_properties.title=COMPANY+' · Plan de inversión y desarrollo técnico · Proyecto eólico '+R.project_code
    scope=model['scope'];generated=datetime.now(ZoneInfo('America/Santiago')).strftime('%d-%m-%Y %H:%M:%S')
    R.cover_info=dict(capacity_label=capacity_label,proposal=proposal,confidence=int(r['confidence']),generated=generated)
    # 01 — Editorial cover, with full-horizon funding distinguished from filters.
    R.page_number+=1;R.c.bookmarkPage('page1');R.c.addOutlineEntry('Portada','page1',level=0)
    R.rect(0,0,R.w,R.h,PAPER);R.rect(0,0,6,R.h,GREEN);R.rect(R.w-205,0,205,R.h,PALE)
    R.text(40,R.h-45,R.company+'  /  PROYECTO '+R.project_code,10,GRAY,True)
    R.text(40,R.h-113,'Plan de inversión',36,INK,True);R.text(40,R.h-157,'y desarrollo técnico',32,INK,True)
    R.para(42,R.h-181,535,('Proyectos eólicos de ' if capacity_kw=='both' else 'Turbina eólica de ')+capacity_label+' · Ingeniería, programación financiera y abastecimiento',15,BLUE)
    R.rule(42,R.h-253,520,GREEN)
    R.text(42,R.h-282,'TOTAL A SOLICITAR · BASE + CONTINGENCIA',9,GRAY,True)
    R.text(42,R.h-326,money(proposal),33,INK,True)
    R.para(42,R.h-344,510,'Monte Carlo · P'+str(int(r['confidence']))+' · '+monte.get('preset','Referencia')+' · Base sin contingencia: '+money(r['base']*factor),10)
    R.para(42,167,520,'Documento técnico para revisar la secuencia de desarrollo, programar sus desembolsos y transparentar los supuestos del capital requerido. Presenta datos publicados y escenarios; no registra gasto ejecutado.',11)
    R.text(R.w-180,R.h-115,capacity_label,22 if capacity_kw=='both' else 32,INK,True);R.para(R.w-180,R.h-142,150,'PLANIFICACIÓN\nINGENIERÍA\nABASTECIMIENTO',10,GRAY)
    R.para(R.w-180,270,145,'Fecha de emisión\n'+generated+'\n\nEstructura\n16 páginas técnicas\n\nFuente\nGantt + Flujo semanal\nDespiece de compras\nParámetros',9)
    R.end()
    # 02 — Clickable, stable index mapped to the actual page order.
    y=R.page('Índice del informe','Navegación técnica · selecciona una fila del índice para ir a la página correspondiente')
    titles=['Portada y capital a solicitar','Índice','Introducción y objetivos del desarrollo','Resumen del capital y presupuesto de ejecución',
        ('Hitos y secuencia del proyecto' if getattr(R,'milestones_only',False) else 'Gantt y secuencia técnica'),'Inyección de recursos · liberación de fondos','Gasto programado semanal','Gasto programado mensual',
        'Presupuesto de ejecución por categoría','Detalle de actividades Gantt','Monte Carlo y capital total a solicitar','Escenarios y sensibilidad',
        'Compras por origen y proveedores','Despiece de compras · primera parte','Despiece de compras · segunda parte','Parámetros, alcance y controles']
    sections=[(f'{i:02d}',title) for i,title in enumerate(titles,1)]
    R.table(32,y,W,['Página','Contenido'],sections,[.6,6],rowh=18,font=9)
    for i in range(len(sections)):R.c.linkRect('', 'page'+str(i+1),(32,y-22-(i+1)*18,R.w-32,y-22-i*18),relative=0,thickness=0)
    R.para(32,123,W,'Alcance del flujo: '+scope+'. El Gantt y las compras conservan sus propios filtros capturados. Las simulaciones mantienen el horizonte completo y los últimos supuestos aplicados.',8)
    R.end()
    # 03 — Explain the actual development and decisions without invented targets.
    y=R.page('Introducción y objetivos del desarrollo','Unir la planificación técnica, el flujo financiero y el abastecimiento en una misma lectura verificable')
    left=32;right=444;cw=365
    R.text(left,y,'CONTEXTO DEL PROYECTO',10,INK,True)
    yy=R.para(left,y-18,cw,('El desarrollo de los proyectos de ' if capacity_kw=='both' else 'El desarrollo de la turbina de ')+capacity_label+' articula actividades de ingeniería, compras, fabricación, integración y puesta en marcha. Cada frente requiere una secuencia temporal y recursos que deben estar disponibles antes de ejecutar sus compromisos.',10)-20
    R.text(left,yy,'QUÉ BUSCAMOS CON ESTE DESARROLLO',10,INK,True)
    yy=R.para(left,yy-18,cw,'Conectar el diseño IFC con las actividades, compras y recursos de cada etapa. La decisión central es disponer de fondos antes de asumir los compromisos: distinguir cuánto se ejecuta, qué se financiará y cuándo debe liberarse el capital. La vista conjunta conserva la identidad de ambos diseños y permite coordinar su desarrollo sin duplicar partidas.' if capacity_kw=='both' else 'Conectar el diseño IFC de '+capacity_label+' con la ingeniería, fabricación, abastecimiento y validación planificados. La decisión central es disponer de fondos antes de asumir compromisos: identificar los conjuntos, calendarizar las actividades y distinguir la necesidad de caja de su fecha de financiación.',10)-20
    R.text(left,yy,'ALCANCE DEL DOCUMENTO',10,INK,True)
    R.para(left,yy-18,cw,'Programación Gantt, desembolsos semanales y mensuales, composición de costos, escenarios de inversión y registro de adquisiciones. Se mantienen las fechas, unidades, IDs y referencias publicadas, junto con sus controles de conciliación.',10)
    objectives=[('01','Planificar la secuencia técnica','Leer categorías, actividades, responsables, predecesoras y fechas para coordinar los frentes de trabajo.'),('02','Dimensionar el capital','Relacionar los desembolsos con el horizonte de ejecución y hacer explícita la reserva de los escenarios.'),('03','Preparar el abastecimiento','Distinguir compras importadas, nacionales y otros orígenes; revisar proveedores, plazos y concentración.'),('04','Revisar decisiones y brechas','Contrastar la base con escenarios y señalar diferencias o datos pendientes sin convertirlos en hechos.')]
    yy=y
    for ident,title,body in objectives:
        R.rect(right,yy-58,365,58,PALE);R.text(right+12,yy-20,ident,14,GREEN,True);R.text(right+44,yy-19,title,10,INK,True);R.para(right+44,yy-27,303,body,8);yy-=75
    R.para(32,75,W,'Criterio de seguimiento: un pago programado no acredita avance físico, recepción de compras ni cierre de una actividad. El informe muestra programación y escenarios; las evidencias de ejecución deben registrarse y validarse en su fuente.',8)
    R.end()
    # 01 — Exact scope, funding distinction and audit flags.
    y=R.page('Capital requerido y presupuesto de ejecución','PROYECTO EÓLICO '+capacity_label+' · Desembolsos planificados, no aportes recibidos ni ejecución real · USD netos sin IVA')
    y=R.kpis(y,[('Presupuesto base',money(data['funding']['base']),'Sin contingencia · proyecto completo'),
        ('Contingencia adicional',money(reserve),'Monte Carlo · P'+str(int(r['confidence']))+' · '+num(data['funding']['rate']*100)+' % de la base'),
        ('Total a solicitar',money(proposal),'Presupuesto base + contingencia adicional'),
        ('Calendario de gasto',str(data['weekly'].date.nunique())+' semanas',when(data['weekly'].date.min())+' a '+when(data['weekly'].date.max()))])
    R.chart(32,y-207,W,205,w);y-=228
    R.para(32,y,W,'Gasto programado del alcance: '+money(total)+' · '+scope+'. Los KPI de presupuesto, contingencia y total a solicitar corresponden al proyecto completo. El gráfico distribuye la contingencia en las fechas base; el calendario simulado puede incluir retrasos.',8.5)
    R.para(32,y-43,W,'Integridad: '+str(len(data.get('issues',[])))+' observaciones de flujo; '+str(len(data.get('detail_issues',[])))+' de Gantt; '+str(len(data.get('purchase_issues',[])))+' de compras. Documento generado '+generated+'.',8)
    R.end()
    # 05 — Schedule immediately after the investment summary.
    milestones_only=getattr(R,'milestones_only',False)
    y=R.page('Hitos y secuencia del proyecto' if milestones_only else 'Gantt y secuencia técnica del proyecto',
        'Hitos declarados · fechas reprogramadas · filtros del Gantt capturados al descargar' if milestones_only else
        'Intervalos publicados · filtros del Gantt capturados al descargar · vista impresa consolidada por categoría')
    gantt=gantt_activities(data,states.get('gantt') or {});dated=[a for a in gantt if a['dated']]
    first=min((a['start'] for a in dated),default=None);last=max((a['end'] for a in dated),default=None)
    y=R.kpis(y,[('Actividades del Gantt',str(len(gantt)),str(len(dated))+' con intervalo válido'),('Primer inicio',when(first),'Fecha de inicio reprogramada'),('Último término',when(last),'Puede superar el horizonte de pagos'),('Hitos declarados',str(sum(a['milestone'] for a in dated)),'Duración cero o actividad identificada como hito')])
    R.gantt(32,y-265,W,255,gantt)
    R.para(32,87,W,
        'Cronología consolidada en una sola lámina. Cada fila conserva el ID y la fecha de un hito; el color lateral identifica su categoría. Los proyectos se distinguen por panel. El detalle íntegro permanece en las notas y en el Gantt interactivo.' if milestones_only else
        'Las bandas representan el intervalo entre el primer inicio y el último término de cada categoría; los trazos internos corresponden a actividades. No implican ocupación continua, avance real ni ruta crítica. El detalle completo y los filtros permanecen disponibles en el Gantt interactivo.',8)
    R.para(32,53,W,'Diferencia de alcance: este gráfico refleja los filtros propios del Gantt. Los importes del resumen anterior conservan los filtros del flujo; el capital Monte Carlo corresponde al horizonte completo.',7)
    R.end()
    # 02 — Every week, not just the major payments.
    from project_release_plan import capital_injections
    injections=capital_injections(data,proposal)
    y=R.page('Inyección de recursos · liberación de fondos',
        str(injections['count'])+' aportes desde el 21-12-2026 · su suma cubre el capital total solicitado · entradas de caja')
    R.kpis(y,[('Capital total a inyectar',money(injections['capital']),'Incluye base y contingencia Monte Carlo'),
        ('Aportes propuestos',str(injections['count']),'Agrupados para financiar períodos de ejecución'),
        ('Primer aporte','21 dic 2026','Cinco aportes; ejecución desde esa fecha')])
    injection_series=pd.DataFrame([dict(date=pd.Timestamp(t['releaseDate']),category='Inyección de recursos',amount=t['amount']) for t in injections['injections']],columns=['date','category','amount'])
    R.chart(32,y-223,W,140,injection_series,cash_role='inyeccion')
    rows_injections=[[str(t['id']),when(t['releaseDate']),when(t['executionStart'])+' / '+when(t['executionEnd']),money(t['amount']),money(t['cumulative'])] for t in injections['injections']]
    table_y=y-233
    end_y=R.table(32,table_y,W,['Aporte','Ingreso propuesto','Período de gasto cubierto','Recursos a ingresar','Ingresado acumulado'],rows_injections,[.6,1.3,2.4,1.65,1.75],{3,4},rowh=18,font=8)
    R.text(38,end_y-21,'TOTAL DE APORTES = CAPITAL SOLICITADO',8,INK,True);R.right(R.w-38,end_y-21,money(injections['capital']),10,INK,True)
    R.para(32,63,W,'Inyección = dinero que ingresa al proyecto. Gasto = uso de esos mismos recursos en la ejecución; no se suma otra vez. Estos aportes cubren el capital completo, independientemente de los filtros de gasto.',7)
    R.end()
    y=R.page('Gasto programado semanal · uso de recursos',scope+' · Salidas de caja previstas · conserva las fechas de ejecución reprogramadas')
    table=[[when(d),money(v),money(weekly.loc[:d].sum())] for d,v in weekly.items()];limit=62;table=table[:limit];split=math.ceil(len(table)/2)
    for i,part in enumerate([table[:split],table[split:]]):R.table(32+i*(W/2+7),y,W/2-9,['Semana de ejecución','Gasto previsto USD','Gasto acumulado USD'],part,[1,1.2,1.3],{1,2},rowh=min(17,350/max(split,1)),font=8)
    R.text(32,69,'GASTO PROGRAMADO DEL ALCANCE: '+money(total),11,INK,True)
    R.para(32,55,W,f'{min(len(weekly),limit)} de {len(weekly)} semanas detalladas. Son usos de los recursos aportados, no solicitudes adicionales de capital. Las semanas con cero y las fechas originales se conservan; el detalle íntegro permanece en HTML/CSV.',7)
    R.end()
    # 03 — Monthly totals derived from weekly authority, avoiding a stale summary.
    y=R.page('Gasto programado mensual · uso de recursos','Agrupación por mes de las fechas semanales · misma base y alcance que las páginas 1 y 2')
    R.chart(32,y-185,W,180,m);y-=199
    rowsm=[[month(d),money(v),num(v/total*100)+' %' if total else '—',money(monthly.loc[:d].sum())] for d,v in monthly.items()]
    R.table(32,y,W,['Mes de ejecución','Gasto previsto USD','Participación','Gasto acumulado USD'],rowsm[:18],[1,1.6,1,1.6],{1,2,3},rowh=min(13,(y-100)/max(len(rowsm[:18]),1)),font=8)
    R.para(32,52,W,'La tabla mensual se calcula desde el flujo semanal. No se sustituye por el resumen mensual de la fuente cuando ambos difieren. '+('Se muestran los primeros 18 meses; consulta el HTML para el horizonte íntegro.' if len(rowsm)>18 else 'La suma mensual coincide con el total del alcance.'),7)
    R.end()
    # 04 — Full category reconciliation and known engineering quantities.
    y=R.page('Presupuesto de ejecución por categoría','Importes del alcance; HH = cantidad declarada de actividades vinculadas, no horas ejecutadas ni prorrateadas por período')
    rowsc=[]
    for name,value in cat.items():
        linked=[a for a in acts if a['category']==name];hh=[a['hh'] for a in linked if finite(a.get('hh'))]
        rowsc.append([name,money(value),num(value/total*100)+' %' if total else '—',str(len(linked)),num(sum(hh)) if hh else 'No informado'])
    y=R.table(32,y,W,['Categoría','Gasto previsto USD','% alcance','Actividades','HH declaradas'],rowsc[:20],[2.5,1.3,1,1,1.2],{1,2,3,4},rowh=18,font=8.5,rowcolors=[category_color(row[0]) for row in rowsc[:20]])
    R.text(38,y-27,'TOTAL CONCILIADO',9,INK,True);R.right(R.w-38,y-27,money(total),12,INK,True)
    R.para(32,y-55,W,'Contingencia aplicada: '+num(model['contingencyRate']*100)+' % sobre cada categoría, incluida Compras. Los importes ya incluyen su reserva; no se suma otra categoría de contingencia. Las HH, cantidades y unidades conservan sus valores originales y no representan avance físico.',8)
    R.end()
    # 05 — Traceable top exposure activities, no invented progress.
    y=R.page('Vinculación técnica con el Gantt','Actividades ordenadas por gasto previsto del alcance · fechas y duración publicadas; el pago no mide avance físico')
    picked=acts[:17];rowsa=[[a['id'],a['label'],when(a.get('start')),when(a.get('end')),num(a.get('duration'),0),money(a.get('includedCost')),num(model['contingencyRate']*100)+' %',money(a.get('reportPlannedCost')),money(a['selectedPayment'])] for a in picked]
    y=R.table(32,y,W,['ID','Actividad / alcance técnico','Inicio','Término','Sem','Base actividad','Conting. %','Total actividad','Pago alcance'],rowsa,[.6,2.8,.9,.9,.4,1.1,.7,1.1,1.1],{4,5,6,7,8},rowh=18,font=7.3,rowcolors=[category_color(a['category']) for a in picked])
    R.para(32,y-20,W,f'Se detallan {len(picked)} de {len(acts)} actividades con pagos en el alcance. Total actividad = base Gantt más contingencia Monte Carlo; no se suma al pago del alcance. El mismo porcentaje se aplica a todas las actividades, incluida Compras. Los nombres conservan su ID de trazabilidad.',8)
    R.para(32,y-64,W,'OBSERVACIONES GANTT: '+(' · '.join(data.get('detail_issues',[])[:3] or ['Sin diferencias detectadas en las conciliaciones disponibles.']))[:280],8)
    R.end()
    # 06 — Applied simulation, full scope explicit, no reusing stale proposals.
    y=R.page('Monte Carlo · dimensionamiento del capital','Horizonte completo de pagos semanales sin contingencia · moneda de impresión USD · últimos supuestos aplicados')
    y=R.kpis(y,[('Presupuesto base',money(r['base']*factor),str(r['included'])+' pagos por categoría/semana'),('Total a solicitar · P'+str(int(r['confidence'])),money(proposal),'Contingencia adicional '+money(reserve)),('Cobertura de trayectoria',num(r['path_coverage']*100)+' %','Todas las fechas simultáneamente'),('Muestras y semilla',num(r['samples'],0),str(r['seed'])+' · '+monte.get('preset',''))])
    settings=r['settings'];assumptions='Sobrecosto triangular '+ '/'.join(num(v) for v in settings['overrun'])+' %; imprevisto '+ '/'.join(num(v) for v in settings['incident'])+' %; P(imprevisto) '+num(settings['incident_probability'])+' %; P(retraso) '+num(settings['delay_probability'])+' %; máximo '+str(settings['max_delay'])+' meses; costo de retraso '+num(settings['delay_cost'])+' %/mes.'
    y=R.para(32,y,W,assumptions,8)-16
    rm=r['monthly'];rowsr=[[month(row['Mes']),money(row['Base calendarizada']*factor),money(row['Inversión propuesta']*factor),money(row['Inversión acumulada']*factor)] for _,row in rm.iterrows()]
    y=R.table(32,y,W,['Mes','Base USD','Necesidad mensual USD','Necesidad acumulada USD'],rowsr[:18],[1,1.5,1.8,1.8],{1,2,3},rowh=min(13,(y-117)/max(len(rowsr[:18]),1)),font=8)
    R.para(32,65,W,'Este perfil ajustado por riesgo representa necesidades de caja, no ingresos de capital. El calendario de aportes figura en «Inyección de recursos». La diferencia de cuantiles acumulados concilia con el capital total solicitado. Supone que el capital no utilizado se conserva. P'+str(int(r['confidence']))+' del total no equivale a la cobertura de toda la trayectoria. No se descuenta caja disponible, aportes futuros ni ingresos.',7.5)
    R.end()
    # 07 — Other methods and conditional sensitivity, never mislabeled probabilities.
    y=R.page('Escenarios y sensibilidad de la inversión','Cuatro métodos sobre la misma base · los métodos no aplicados usan sus valores iniciales identificados')
    comparison=bundle['comparison'];rowsb=[[row['Método'],money(row['Base calendarizada']*factor),money(row['Inversión del plan']*factor),money(row['Reserva sobre la base']*factor),row['Supuestos']] for _,row in comparison.iterrows()]
    y=R.table(32,y,W,['Método','Base USD','Plan USD','Reserva USD','Origen de supuestos'],rowsb,[1.8,1.2,1.2,1.2,2],{1,2,3},rowh=22,font=8)
    maps=bundle['maps'];R.text(32,y-29,'INVERSIÓN CONDICIONAL · MILES DE USD',10,INK,True)
    R.heatmap(32,y-241,420,195,[num(v,0) for v in maps['delays']],[num(v,1)+' %' for v in maps['overrun']],np.asarray(maps['totals'])*factor)
    cfg=bundle['configs'];stress=cfg['Pruebas de estrés'];case=stress['cases'].loc[stress['cases']['Escenario'].eq(stress['selected'])].iloc[0]
    detail='Estrés seleccionado: '+stress['selected']+'. '+ '; '.join(str(k)+': '+num(v) for k,v in case.items() if k!='Escenario')+'.'
    yy=R.para(480,y-37,325,detail,8)-12
    ranges=cfg['Sensibilidad tornado']['ranges'];detail='Tornado · mínimo / referencia / máximo: '+ '; '.join(str(row['Variable'])+' '+ '/'.join(num(row[k]) for k in ['Mínimo','Referencia','Máximo']) for _,row in ranges.iterrows())+'.'
    yy=R.para(480,yy,325,detail,8)-12
    sb=cfg['Sensibilidad Sobol'];ss=sb['settings'];detail='Sobol: '+sb['preset']+' · N='+str(sb['samples'])+' · P'+str(sb['confidence'])+'. Sobrecosto '+ '/'.join(num(v) for v in ss.overrun)+' %; imprevisto '+ '/'.join(num(v) for v in ss.incident)+' %; probabilidades '+num(ss.incident_probability)+' / '+num(ss.delay_probability)+' %; retraso máximo '+str(ss.max_delay)+' meses, costo '+num(ss.delay_cost)+' %/mes.'
    R.para(480,yy,325,detail,8)
    R.para(32,65,W,'Los valores del mapa son inversión total condicional, no reserva adicional. Los rangos y costos exploratorios no están calibrados con una base histórica. Referencias del mapa: costo por mes '+num(maps['delay_cost'])+' %, imprevisto '+num(maps['incident'])+' %.',7.5)
    R.end()
    # 12 — Origin counts and supplier exposure, without inferring country or orders.
    y=R.page('Abastecimiento · origen y proveedores','Líneas de compra del registro filtrado · importación, suministro nacional y otros orígenes se conservan según la fuente')
    procurement=procurement_summary(purchases);total_buy=procurement['total']
    y=R.kpis(y,[('Compras del alcance',str(procurement['count'])+' líneas',money(total_buy)),('Líneas importadas',str(procurement['imported']['count']),money(procurement['imported']['amount'])),('Líneas nacionales',str(procurement['national']['count']),money(procurement['national']['amount'])),('Proveedor por confirmar',str(procurement['pendingCount'])+' líneas',str(procurement['supplierCount'])+' referencias de proveedor')])
    orig=[[r['label'],str(r['count']),money(r['amount']),num(r['amount']/total_buy*100)+' %' if total_buy else '—'] for r in procurement['origins']]
    origin_bottom=R.table(32,y,385,['Origen publicado','Líneas','Importe USD','% costo'],orig[:5],[1.5,.5,1.2,.7],{1,2,3},rowh=19,font=8)
    txt='Plazo máximo informado: '+(num(procurement['maxLead'],1)+' semanas' if procurement['maxLead'] is not None else 'sin dato')+'. '+str(procurement['knownLead'])+' de '+str(procurement['count'])+' líneas con plazo. Las tres mayores referencias de proveedor concentran '+num(procurement['topThreeShare']*100)+' % del costo seleccionado.'
    R.para(445,y,360,txt,9)
    R.para(445,y-65,360,'Se cuentan líneas del despiece, no piezas, kg o HH agregadas. '+str(procurement['otherCount'])+' líneas corresponden a otros orígenes. Nacional incluye etiquetas Chile o Nacional; la tabla conserva el origen original. La referencia de proveedor no acredita una orden emitida.',8)
    sy=min(origin_bottom,y-116)-16
    top=procurement['suppliers'][:10];supplier_rows=[[r['label'],str(r['count']),money(r['amount']),num(r['amount']/total_buy*100)+' %' if total_buy else '—',num(r['maxLead'],1) if r['maxLead'] is not None else 'Sin dato','Por confirmar' if r['pending'] else 'Referencia publicada'] for r in top]
    R.table(32,sy,W,['Proveedor / referencia','Líneas','Importe USD','% costo','Máx. sem','Condición del texto'],supplier_rows,[2.6,.5,1.1,.7,.6,1.5],{1,2,3,4},rowh=14,font=7.6)
    R.para(32,61,W,'Se muestran '+str(len(top))+' de '+str(procurement['supplierCount'])+' referencias, ordenadas por importe. Las menciones «por definir» o «a confirmar» se identifican como pendientes; los demás nombres se presentan como referencias, no como proveedores homologados. Los costos de compra ya están incluidos en el presupuesto.',7.5)
    R.end()
    # 08–09 — All 47 current purchase rows, original quantities and supplier references.
    shown=purchases[:60];half=math.ceil(len(shown)/2);purchase_total=sum(row['total'] for row in purchases if finite(row.get('total')))
    for part,index in [(shown[:half],1),(shown[half:],2)]:
        y=R.page('Despiece técnico de compras · '+str(index)+' de 2','Filtros de compras capturados al descargar · cantidades, precios y plazos de la fuente · USD netos')
        R.text(32,y,money(purchase_total)+' · '+str(len(purchases))+' líneas seleccionadas',13,INK,True);y-=22
        rowsp=[[a['id'],a['label'],a.get('activity') or '—',num(a.get('quantity')),a.get('unit') or '—',money(a.get('price')),money(a.get('total')),num(a.get('leadWeeks'),1) if finite(a.get('leadWeeks')) else '—',a.get('supplier') or 'Por definir'] for a in part]
        y=R.table(32,y,W,['ID','Componente / servicio','Gantt','Cant.','Un.','Precio USD','Total USD','Sem','Proveedor'],rowsp,[.6,2.8,.65,.6,.4,.9,1,.45,1.65],{3,5,6,7},rowh=min(16,(y-122)/max(half,1)),font=7.3)
        risk=(states.get('purchases') or {}).get('risk')
        if index==2 and risk:
            R.text(32,86,'ESCENARIO DE COMPRAS: orden '+safe(risk.get('orderDate'))+' · precio '+num(risk.get('price'))+' % · plazo adicional '+num(risk.get('delay'))+' sem · costo de atraso '+num(risk.get('weeklyCost'))+' %/sem.',7,GRAY)
        R.para(32,68,W,f'{len(shown)} de {len(purchases)} líneas detalladas entre ambas páginas; textos abreviados para impresión, identificables por ID. Los plazos sin dato no se sustituyen por cero. Estos costos ya están incluidos en el Gantt: no se añaden al flujo ni a la base de Monte Carlo.',7.5)
        R.end()
    # 10 — Controls, source provenance and published parameters, not fictitious validation.
    y=R.page('Parámetros, alcance y controles de calidad','Trazabilidad documental · lectura de valores publicados; el informe no modifica la planilla de origen')
    general=(data.get('parameters') or {}).get('general',[])
    def param_value(a):
        v=a.get('value')
        if a.get('kind')=='date':return when(v)
        if a.get('kind')=='percent':return num(v*100)+' %' if finite(v) else 'Sin dato'
        return num(v) if finite(v) else safe(v)
    paramrows=[[a.get('label',a.get('name','Parámetro')),param_value(a),a.get('unit',''),a.get('cell','')] for a in general]
    y=R.table(32,y,W,['Parámetro de planificación','Valor aplicado','Unidad','Referencia'],paramrows,[2.8,1.5,1,.8],rowh=19,font=8)-20
    R.text(32,y,'CONCILIACIÓN Y DIFERENCIAS DETECTADAS',9,INK,True);y-=14
    notes=[*data.get('issues',[]),*data.get('detail_issues',[]),*data.get('purchase_issues',[])]
    if not notes:notes=['Sin diferencias en los controles automáticos disponibles; esto no equivale a una auditoría financiera.']
    for note in notes[:6]:y=R.para(32,y,W,'• '+note,8)-5
    y-=6;R.text(32,y,'CRITERIOS DE INTERPRETACIÓN',9,INK,True);y-=12
    y=R.para(32,y,W,'Los meses del PDF derivan del semanal para conservar su conciliación. El detalle Gantt conserva fechas y unidades de la fuente. No se infiere avance físico, emisión de órdenes, cumplimiento real ni ruta crítica a partir de pagos o plazos. El análisis de compras usa escenarios hipotéticos y no altera la inversión publicada. La comparación financiera emplea el horizonte completo; el registro de compras conserva sus propios filtros.',8)-12
    y=R.para(32,y,W,'Moneda original del flujo: USD. Monte Carlo del tablero: '+currency+('; convertido a USD con '+num(fx)+' CLP/USD.' if currency=='CLP' else '; sin reconversión.')+' El tipo de cambio de Parámetros se conserva como dato de fuente y no reemplaza el selector del tablero.',8)-12
    R.para(32,y,W,'Fuente publicada: '+data.get('url','Sin URL')+'\nAlcance capturado: '+scope+'\nGenerado: '+generated+' · documento técnico de planificación, sin certificación de gastos ejecutados.',7)
    R.end();return R.finish()
