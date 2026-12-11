"""Technical PowerPoint with three IFC slides directly after the introduction.

The original 15 sections retain their calculations and filters from the PDF.
The complete assembly and two panel-based parts views occupy slides 4–6.
The production export stays self-contained in the Python Streamlit service.
"""
import base64
from html import escape, unescape
from io import BytesIO
import math

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Pt
from pptx.oxml.ns import qn
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import Paragraph
import pandas as pd

from project_pdf_report import Report, build_project_pdf, safe
from project_report_style import PPTX_COMPANY as COMPANY,INK,SECONDARY,ACCENT,MUTED,LINE,PALE,PAPER,BAND,MASTHEAD,MASTHEAD_MUTED
from project_pdf_report import month, when, category_color

# Keep the PDF and PowerPoint renderers on one editorial palette.
THEME={'#254958':INK,'#42697f':SECONDARY,'#5d8b80':ACCENT,
       '#78929e':MUTED,'#dce6e9':LINE,'#f1f6f5':PALE,
       '#f0f5f3':PALE,'#f8fafa':BAND}


def color(value):
    original=colors.HexColor(value) if isinstance(value,str) else value
    hexcode='#%02x%02x%02x'%tuple(round(v*255) for v in original.rgb())
    return RGBColor.from_string(THEME.get(hexcode,hexcode)[1:])


class Path:
    def __init__(self):self.points=[];self.closed=False
    def moveTo(self,x,y):self.points.append((x,y))
    def lineTo(self,x,y):self.points.append((x,y))
    def close(self):self.closed=True


class SlideCanvas:
    """Small vector canvas adapter for the primitives used by the PDF renderer."""
    def __init__(self,report):
        self.report=report;self.fill=colors.black;self.stroke=colors.black
        self.linewidth=.6;self.font='Tech';self.size=9;self.tx=0;self.ty=0;self.angle=0;self.stack=[];self.links=[]
    @property
    def slide(self):return self.report.slide
    def point(self,x,y):
        a=math.radians(self.angle)
        return x*math.cos(a)-y*math.sin(a)+self.tx,x*math.sin(a)+y*math.cos(a)+self.ty
    def setFillColor(self,v):self.fill=v
    def setStrokeColor(self,v):self.stroke=v
    def setLineWidth(self,v):self.linewidth=v
    def setFont(self,name,size):self.font=name;self.size=size
    def saveState(self):self.stack.append((self.fill,self.stroke,self.linewidth,self.font,self.size,self.tx,self.ty,self.angle))
    def restoreState(self):self.fill,self.stroke,self.linewidth,self.font,self.size,self.tx,self.ty,self.angle=self.stack.pop()
    def translate(self,x,y):self.tx,self.ty=self.point(x,y)
    def rotate(self,a):self.angle+=a
    def bookmarkPage(self,*a,**k):pass
    def addOutlineEntry(self,*a,**k):pass
    def linkRect(self,label,destination,rect,**kwargs):self.links.append((self.slide,destination,rect))
    def rect(self,x,y,w,h,fill=0,stroke=1):
        x,y=self.point(x,y)
        shape=self.slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,Pt(x),Pt(self.report.h-y-h),Pt(max(w,.01)),Pt(max(h,.01)))
        style=shape._element.find(qn('p:style'))
        if style is not None:shape._element.remove(style)
        shape.fill.solid() if fill else shape.fill.background()
        if fill:shape.fill.fore_color.rgb=color(self.fill)
        if stroke:shape.line.color.rgb=color(self.stroke);shape.line.width=Pt(self.linewidth)
        else:shape.line.fill.background()
        return shape
    def line(self,x1,y1,x2,y2):
        x1,y1=self.point(x1,y1);x2,y2=self.point(x2,y2)
        s=self.slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,Pt(x1),Pt(self.report.h-y1),Pt(x2),Pt(self.report.h-y2))
        s.line.color.rgb=color(self.stroke);s.line.width=Pt(self.linewidth)
    def beginPath(self):return Path()
    def drawPath(self,path,fill=0,stroke=1):
        if not path.points:return
        points=[self.point(x,y) for x,y in path.points]
        points=[(int(Pt(x)),int(Pt(self.report.h-y))) for x,y in points]
        builder=self.slide.shapes.build_freeform(*points[0]);builder.add_line_segments(points[1:],close=path.closed)
        shape=builder.convert_to_shape()
        # Keep the native line style (needed for open custom paths), but remove
        # theme effects so Gantt milestones and plotted lines have no shadow.
        style=shape._element.find(qn('p:style'))
        if style is not None:
            effects=style.find(qn('a:effectRef'))
            if effects is not None:effects.set('idx','0')
        if fill:shape.fill.solid();shape.fill.fore_color.rgb=color(self.fill)
        else:shape.fill.background()
        if stroke:shape.line.color.rgb=color(self.stroke);shape.line.width=Pt(self.linewidth)
        else:shape.line.fill.background()
    def drawString(self,x,y,text):return self.draw_text(x,y,text)
    def drawRightString(self,x,y,text):
        return self.draw_text(x-pdfmetrics.stringWidth(str(text),self.font,self.size),y,text)
    def draw_text(self,x,y,text):
        x,y=self.point(x,y);text=str(text)
        width=max(8,pdfmetrics.stringWidth(text,self.font,self.size)+3)
        shape=self.slide.shapes.add_textbox(Pt(x),Pt(self.report.h-y-self.size*.97),Pt(width),Pt(self.size*1.5))
        shape.rotation=(-self.angle)%360
        tf=shape.text_frame;tf.clear();tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
        tf.word_wrap=False;tf.auto_size=MSO_AUTO_SIZE.NONE
        p=tf.paragraphs[0];p.space_before=p.space_after=Pt(0);p.line_spacing=1
        run=p.add_run();run.text=text;run.font.name='Arial';run.font.size=Pt(self.size);run.font.bold=self.font=='TechBold';run.font.color.rgb=color(self.fill)
        # Record semantic content in speaker notes for accessible source tracing.
        self.report.notes.append(text)
        return shape
    def showPage(self):pass


class PowerPointReport(Report):
    company=COMPANY
    milestones_only=True

    def gantt(self,x,y,w,h,activities):
        milestones=sorted((a for a in activities if a.get('dated') and a.get('milestone')),
                          key=lambda a:(a['end'],str(a['id'])))
        if not milestones:
            self.para(x,y+h,w,'No hay hitos declarados con fechas válidas en los filtros del Gantt.')
            return
        start=min(pd.Timestamp(a['end']) for a in milestones)-pd.Timedelta(days=14)
        end=max(pd.Timestamp(a['end']) for a in milestones)+pd.Timedelta(days=20)
        left=x+285;right=x+w-12;bottom=y+35;top=y+h-18
        span=max((end-start).total_seconds(),86400)
        xx=lambda d:left+(pd.Timestamp(d)-start).total_seconds()/span*(right-left)
        for d in pd.date_range(start.to_period('M').start_time,end,freq='MS'):
            if d<start:continue
            pos=xx(d);self.c.setStrokeColor(colors.HexColor(LINE));self.c.setLineWidth(.5)
            self.c.line(pos,bottom,pos,top);self.text(pos+2,top+7,month(d),6.5,MUTED)
        rh=(top-bottom)/len(milestones)
        for i,a in enumerate(milestones):
            yy=top-(i+.5)*rh;col=category_color(a.get('category') or 'Sin categoría')
            self.text(x,yy+2,str(a['id'])+' · '+str(a['label'])[:43],7.5,INK,True)
            self.text(x,yy-7,str(a.get('category') or 'Sin categoría')[:43],6.5,MUTED)
            self.right(left-10,yy-2,when(a['end']),7,MUTED)
            mx=xx(a['end']);self.c.setFillColor(colors.HexColor(col));path=self.c.beginPath()
            path.moveTo(mx,yy+4);path.lineTo(mx+4,yy);path.lineTo(mx,yy-4);path.lineTo(mx-4,yy);path.close()
            self.c.drawPath(path,fill=1,stroke=0);self.rule(x,yy-rh/2,w,LINE)
        self.text(x,y+12,'HITO / CATEGORÍA / FECHA · ROMBO: FECHA DE TÉRMINO PUBLICADA',6.5,MUTED)

    def __init__(self,fetched,image=None,views=None):
        # Register the same metrics as the PDF without creating a PDF file.
        import reportlab
        from pathlib import Path
        from reportlab.pdfbase.ttfonts import TTFont
        fonts=Path(reportlab.__file__).parent/'fonts'
        for name,file in [('Tech','Vera.ttf'),('TechBold','VeraBd.ttf')]:
            if name not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(name,str(fonts/file)))
        from reportlab.lib.pagesizes import landscape,A4
        self.w,self.h=landscape(A4);self.fetched=fetched;self.page_number=0
        self.deck=Presentation();self.deck.slide_width=Pt(self.w);self.deck.slide_height=Pt(self.h)
        self.deck.core_properties.title=COMPANY+' · Plan de inversión y desarrollo técnico · Proyecto eólico V80'
        self.deck.core_properties.author=COMPANY;self.slide=self.deck.slides.add_slide(self.deck.slide_layouts[6]);self.c=SlideCanvas(self)
        self.notes=[];self.image=image;self.views=views or [];self.total_pages=18 if self.views else 15
        self.index_top=None
    def table(self,x,y,width,headers,rows,*args,**kwargs):
        if self.page_number==2 and self.views:
            titles=[r[1] for r in rows]
            titles[3:3]=['Turbina V80 · ensamble completo','Turbina V80 · despiece de rotor y estructura','Turbina V80 · eje, soportes y tren de potencia']
            rows=[(f'{i:02d}',title) for i,title in enumerate(titles,1)]
            kwargs['rowh']=15
            self.index_top=y
        return super().table(x,y,width,headers,rows,*args,**kwargs)
    def para(self,x,y,w,text,size=9,color=MUTED):
        # Exactly the PDF line wrapping, written as editable PowerPoint text.
        text=safe(text).replace('este PDF','este informe').replace('del PDF','del informe').replace('15 páginas técnicas','15 diapositivas técnicas')
        p=Paragraph(escape(text).replace('\n','<br/>'),ParagraphStyle('body',fontName='Tech',fontSize=size,leading=size*1.55))
        _,height=p.wrap(w,1000)
        for i,line in enumerate(p.blPara.lines):
            words=line[1] if isinstance(line,tuple) else [getattr(v,'text','') for v in line.words]
            self.text(x,y-size-i*size*1.55,unescape(' '.join(words)),size,color)
        return y-height
    def page(self,title,subtitle):
        if self.page_number:self.slide=self.deck.slides.add_slide(self.deck.slide_layouts[6])
        self.notes=[]
        y=super().page(title,subtitle)
        # Graphite masthead, warm paper and a restrained copper rule.
        # Recolor existing header texts rather than covering the original content.
        for shape in list(self.slide.shapes):
            if shape.has_text_frame:
                for p in shape.text_frame.paragraphs:
                    for run in p.runs:run.font.color.rgb=RGBColor.from_string('FFFFFF' if run.font.size and run.font.size.pt>=20 else MASTHEAD_MUTED[1:])
        background=self.slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,0,Pt(self.w),Pt(99))
        style=background._element.find(qn('p:style'))
        if style is not None:background._element.remove(style)
        background.fill.solid();background.fill.fore_color.rgb=RGBColor.from_string(MASTHEAD[1:]);background.line.fill.background()
        tree=self.slide.shapes._spTree;tree.remove(background._element);tree.insert(3,background._element)
        self.rect(0,self.h-4,self.w,4,ACCENT);self.rect(32,self.h-101,55,2,ACCENT)
        return y
    def end(self):
        if self.page_number==1:self.decorate_cover()
        super().end()
        self.slide.notes_slide.notes_text_frame.text='\n'.join(self.notes)
    def decorate_cover(self):
        # Keep every source cover text item, but use the side rail for the IFC view.
        self.rect(0,self.h-6,self.w,6,ACCENT)
        self.rect(40,self.h-61,70,2,ACCENT)
        if self.image:
            pic=self.slide.shapes.add_picture(BytesIO(self.image),Pt(self.w-195),Pt(195),width=Pt(185),height=Pt(120))
            # The viewer canvas is wide. Crop its blank side margins without
            # changing or regenerating the user's turbine geometry/image.
            iw,ih=pic.image.size;aspect=iw/ih;frame=185/120
            if aspect>frame:pic.crop_left=pic.crop_right=(1-frame/aspect)/2
            else:pic.crop_top=pic.crop_bottom=(1-aspect/frame)/2
            self.text(self.w-180,274,'ENSAMBLE IFC · VISTA DEL ANÁLISIS',5.5,MUTED)
    def picture(self,raw,x,top,width,height):
        from PIL import Image
        with Image.open(BytesIO(raw)) as im:iw,ih=im.size
        scale=min(width/iw,height/ih);w,h=iw*scale,ih*scale
        return self.slide.shapes.add_picture(BytesIO(raw),Pt(x+(width-w)/2),Pt(top+(height-h)/2),width=Pt(w),height=Pt(h))
    def assembly_page(self,view):
        self.page('Turbina V80 · ensamble completo',
            'Arquitectura del conjunto · referencia visual antes del despiece por sistemas')
        self.picture(view['raw'],40,118,385,395)
        self.rect(455,100,1,350,LINE)
        x=480;w=self.w-x-38
        self.text(x,self.h-143,'DEL ENSAMBLE A SUS CONJUNTOS',9,ACCENT,True)
        groups=[('01 / ROTOR','Palas, brazos y conjuntos asociados al rotor.'),
                ('02 / INTEGRACIÓN MECÁNICA','Eje, soportes y tren de potencia.'),
                ('03 / SOPORTE ESTRUCTURAL','Torre, conexiones, fijaciones, fundación y morteros.')]
        yy=self.h-180
        for title,body in groups:
            self.text(x,yy,title,9,INK,True);self.para(x,yy-12,w,body,9,MUTED);yy-=67
        self.text(x,yy,str(len(view['layers']))+' CONJUNTOS IFC',10,INK,True)
        self.text(x,yy-19,f'{sum(l["count"] for l in view["layers"]):,} elementos representados'.replace(',','.'),9,MUTED)
        self.para(32,66,self.w-64,'Modelo de referencia: '+view.get('source','Ensamble IFC V80')+'. Las siguientes dos láminas aíslan los conjuntos para facilitar su identificación.',8,MUTED)
        self.end()
    def parts_page(self,view):
        overview=view['kind']=='exploded'
        self.page('Turbina V80 · '+('rotor y estructura' if overview else 'eje, soportes y tren de potencia'),
            'Despiece por conjuntos · vistas aisladas del IFC original · cada panel se reencuadra para mostrar el detalle')
        columns=3 if overview else 2
        gap=16;cw=(self.w-64-gap*(columns-1))/columns
        rowheight=194 if overview else 382
        for i,panel in enumerate(view['panels']):
            col,row=i%columns,i//columns;x=32+col*(cw+gap);top=124+row*rowheight
            layer=panel['layer'];number=layer.get('number',i+1)
            self.rect(x,self.h-top-3,cw,2,layer['color'])
            self.text(x+2,self.h-top-18,f'{number:02d}  '+layer['name'],8.5,INK,True)
            self.picture(panel['raw'],x,top+24,cw,141 if overview else 304)
            self.text(x+2,self.h-top-(181 if overview else 352),f'{layer["count"]:,} elementos IFC'.replace(',','.'),7,MUTED)
        self.para(32,62,self.w-64,'Vistas independientes a distinta escala de encuadre. Se conserva la geometría original; la disposición de los paneles no representa distancias ni una secuencia de desmontaje.',8,MUTED)
        self.end()
    def finish(self):
        if self.page_number!=15 or len(self.deck.slides)!=15:raise ValueError('Faltan secciones del informe técnico original.')
        if self.views:
            self.assembly_page(self.views[0])
            for view in self.views[1:]:self.parts_page(view)
            # Move the three IFC slides immediately after the introduction.
            ids=self.deck.slides._sldIdLst
            additions=list(ids)[15:]
            for item in additions:ids.remove(item)
            for i,item in enumerate(additions,3):ids.insert(i,item)
            links=[]
            for sl,destination,rect in self.c.links:
                if sl==self.deck.slides[1]:continue
                page=int(destination.removeprefix('page'))
                links.append((sl,'page'+str(page+3 if page>3 else page),rect))
            self.c.links=links
            for i in range(self.total_pages):
                self.c.links.append((self.deck.slides[1],'page'+str(i+1),
                    (32,self.index_top-22-(i+1)*15,self.w-32,self.index_top-22-i*15)))
            for i,slide in enumerate(self.deck.slides,1):
                for shape in slide.shapes:
                    if not shape.has_text_frame:continue
                    for paragraph in shape.text_frame.paragraphs:
                        for run in paragraph.runs:
                            if run.text.startswith('REGISTRO TÉCNICO ·'):
                                run.text=f'REGISTRO TÉCNICO · {i:02d}'
                            elif run.text.startswith('FLUJO DE CAJA · V80  |'):
                                run.text=f'FLUJO DE CAJA · V80  |  {i:02d} / {self.total_pages}'
                            else:run.text=run.text.replace('15 diapositivas técnicas','18 diapositivas técnicas')
        if len(self.deck.slides)!=self.total_pages:raise ValueError('Número de láminas de turbina no válido.')
        for slide,destination,(x1,y1,x2,y2) in self.c.links:
            index=int(destination.removeprefix('page'))-1
            shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,Pt(x1),Pt(self.h-y2),Pt(x2-x1),Pt(y2-y1))
            style=shape._element.find(qn('p:style'))
            if style is not None:shape._element.remove(style)
            shape.fill.background();shape.line.fill.background();shape.click_action.target_slide=self.deck.slides[index]
        output=BytesIO();self.deck.save(output);return output.getvalue()


def build_project_pptx(data,states,monte,bundle,currency='USD',fx=980.):
    turbine=states.get('turbine') or {}
    def decode_image(image):
        if not isinstance(image,str) or not image.startswith('data:image/png;base64,') or len(image)>16_000_000:raise ValueError('La imagen de la turbina no es válida.')
        raw=base64.b64decode(image.split(',',1)[1],validate=True)
        # Verify the data before passing it to the PowerPoint image backend.
        from PIL import Image
        with Image.open(BytesIO(raw)) as check:check.verify()
        return raw
    raw=decode_image(turbine['image']) if turbine.get('image') else None
    views=turbine.get('reportViews') or []
    if views:
        if len(views)!=3 or [v.get('kind') for v in views]!=['assembled','exploded','drive']:
            raise ValueError('Se requieren el ensamble completo y las dos vistas de despiece.')
        views=[dict(v) for v in views]
        views[0]['raw']=decode_image(views[0].get('image'))
        for view in views:
            if not view.get('layers') or len(view['layers'])>8:raise ValueError('Faltan los conjuntos de la vista de turbina.')
        for view,max_panels in zip(views[1:],[6,2]):
            panels=view.get('panels') or []
            if len(panels)!=len(view['layers']) or not 1<=len(panels)<=max_panels:
                raise ValueError('Faltan paneles del despiece IFC.')
            view['panels']=[dict(panel,raw=decode_image(panel.get('image'))) for panel in panels]
    return build_project_pdf(data,states,monte,bundle,currency,fx,
        _report_factory=lambda fetched:PowerPointReport(fetched,raw,views))
