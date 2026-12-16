"""Editorial cover and linked contents, built from editable PowerPoint elements."""
from project_report_style import INK,ACCENT,MUTED,PAPER,PALE,LINE,MASTHEAD,MASTHEAD_MUTED
from project_pdf_report import money


def box(r,x,top,width,height,fill):return r.rect(x,r.h-top-height,width,height,fill)
def text(r,x,top,value,size=9,fill=INK,bold=False):return r.text(x,r.h-top-size,value,size,fill,bold)


def clear_slide(r):
    for shape in list(r.slide.shapes):
        element=shape._element;element.getparent().remove(element)


def draw_cover(r):
    info=r.cover_info;clear_slide(r)
    split=490;box(r,0,0,r.w,r.h,PAPER);box(r,0,0,split,r.h,MASTHEAD)
    box(r,0,0,r.w,5,ACCENT)
    text(r,38,40,r.company,12,PAPER,True);box(r,38,72,48,2,ACCENT)
    text(r,38,99,'INGENIERÍA  /  CAPITAL  /  EJECUCIÓN',8,MASTHEAD_MUTED)
    box(r,38,125,228,25,'#353C3F');text(r,50,132,info['capacity_label'],10,PAPER,True)
    text(r,36,173,'Plan de inversión',33,PAPER,True)
    text(r,36,214,'y desarrollo',33,PAPER,True)
    text(r,36,255,'tecnológico',33,PAPER,True)
    text(r,39,310,'Diseño eólico, recursos y secuencia de ejecución.',10,MASTHEAD_MUTED)
    box(r,38,353,414,103,'#30373A');box(r,38,353,3,103,ACCENT)
    text(r,54,369,'CAPITAL TOTAL A SOLICITAR',8.5,MASTHEAD_MUTED,True)
    text(r,52,388,money(info['proposal']),31,PAPER,True)
    text(r,54,433,'Base + contingencia Monte Carlo · P'+str(info['confidence']),8.5,MASTHEAD_MUTED)
    text(r,39,486,'INICIO DE EJECUCIÓN',7.5,MASTHEAD_MUTED,True)
    text(r,39,502,'21 diciembre 2026',12,PAPER,True)
    text(r,275,486,'INYECCIÓN DE RECURSOS',7.5,MASTHEAD_MUTED,True)
    text(r,275,502,'5 aportes de capital',12,PAPER,True)
    text(r,39,554,'INFORME TÉCNICO DE INVERSIÓN',7.5,MASTHEAD_MUTED)
    right=516;text(r,right,41,'ACTIVO TECNOLÓGICO · MODELO CAD',8,ACCENT,True)
    assembled=[v for v in r.views if v['kind']=='assembled']
    heading=['Dos diseños.','Una estrategia de inversión.'] if len(assembled)>1 else ['Del diseño','al plan de ejecución.']
    for i,line in enumerate(heading):text(r,right,64+i*25,line,19,INK,True)
    if assembled:
        gap=12;available=r.w-right-24;cw=(available-gap*(len(assembled)-1))/len(assembled)
        for i,view in enumerate(assembled):
            x=right+i*(cw+gap);capacity=view.get('capacity_kw',80)
            text(r,x+4,135,str(capacity)+' kW',14,INK,True)
            text(r,x+4,156,'ENSAMBLE ORIGINAL',6.5,MUTED)
            r.picture(view['raw'],x,185,cw,280)
    elif r.image:
        r.picture(r.image,right,151,r.w-right-25,314)
    else:
        box(r,right,160,r.w-right-25,300,PALE)
        text(r,right+20,280,'Proyecto eólico',18,INK,True)
        text(r,right+20,310,info['capacity_label'],24,ACCENT,True)
    box(r,right,486,r.w-right-27,1,LINE)
    text(r,right,501,'BASE DOCUMENTAL',7.5,MUTED,True)
    text(r,right,518,'CAD · Gantt · Flujo de caja · Compras',8.5,INK)
    text(r,right,550,'EMISIÓN  '+info['generated'][:10],7.5,MUTED)
    r.right(r.w-27,20,f'01 / {r.total_pages}',8,MUTED)


def draw_index(r,source_titles):
    clear_slide(r);box(r,0,0,r.w,r.h,PAPER);box(r,0,0,r.w,99,MASTHEAD);box(r,0,0,r.w,4,ACCENT)
    text(r,32,22,r.company+'  /  GUÍA DEL INFORME',8,MASTHEAD_MUTED,True)
    text(r,32,43,'Contenido del informe',29,PAPER,True)
    r.right(r.w-32,r.h-30,'REGISTRO TÉCNICO · 02',8,MASTHEAD_MUTED)
    text(r,32,77,'Seis bloques para evaluar el diseño, el capital y la ejecución.',9,MASTHEAD_MUTED)
    text(r,32,110,'SELECCIONA UN TEMA PARA IR DIRECTAMENTE A SU LÁMINA',7,ACCENT,True)
    source=list(source_titles);entries=[(i+1,title,'source',i) for i,title in enumerate(source)]
    model_entries=[(0,r.view_title(v),'model',0) for v in r.views]
    entries[3:3]=model_entries
    entries=[(i+1,title,kind,original) for i,(_,title,kind,original) in enumerate(entries)]
    groups=[('Contexto y objetivos',[]),('Diseño y tecnología CAD',[]),('Capital y ejecución',[]),
        ('Riesgo y escenarios',[]),('Compras y proveedores',[]),('Supuestos y controles',[])]
    for entry in entries:
        page,title,kind,original=entry
        group=1 if kind=='model' else 0 if original<=2 else 2 if original<=9 else 3 if original<=11 else 4 if original<=14 else 5
        groups[group][1].append(entry)
    gap=16;cw=(r.w-64-gap)/2;height=125;r.editorial_index_links=[]
    for i,(title,items) in enumerate(groups):
        x=32+(i%2)*(cw+gap);top=132+(i//2)*(height+12)
        box(r,x,top,cw,height,PALE);box(r,x,top,3,height,ACCENT)
        text(r,x+13,top+10,f'{i+1:02d}',18,ACCENT,True)
        text(r,x+48,top+13,title,11,INK,True)
        for j,(page,label,_,_) in enumerate(items):
            row=top+36+j*11.5
            text(r,x+15,row,f'{page:02d}',8.2,ACCENT,True)
            text(r,x+42,row,label,8.2,INK)
            r.editorial_index_links.append((r.slide,'page'+str(page),(x+10,r.h-row-11,cw+x-10,r.h-row+1)))
        if not items:text(r,x+15,top+47,'Consulta el modelo activo en la aplicación.',8,MUTED)
    text(r,32,543,str(r.total_pages)+' láminas · navegación directa · cifras y supuestos trazables',7.5,MUTED)
