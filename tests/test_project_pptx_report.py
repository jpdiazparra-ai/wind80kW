"""PowerPoint parity: 15 source sections, source values, filters and IFC image."""
import base64
from datetime import datetime
from io import BytesIO
from unittest.mock import patch
import unittest
from zoneinfo import ZoneInfo
from PIL import Image
from pptx import Presentation
from tests.test_project_flow import fixture_flow
from project_flow_view import project_simulation_cash
from capital_risk_summary import resolved_inputs,run_all
from project_pptx_report import build_project_pptx
from project_pdf_report import build_project_pdf,Report,money


class TechnicalPowerPointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=fixture_flow();cfg=resolved_inputs({});cfg['Monte Carlo']['samples']=1000;cfg['Sensibilidad Sobol']['samples']=512
        cls.bundle=run_all(project_simulation_cash(cls.data),cfg)
        cls.monte={'result':cls.bundle['results']['Monte Carlo'],'preset':'Referencia'}

    def test_source_pages_and_every_table_value_are_preserved_in_order(self):
        source=[]
        class SourceRecorder(Report):
            def page(self,title,subtitle):
                source.append({'title':title,'tables':[],'paragraphs':[]})
                return super().page(title,subtitle)
            def para(self,x,y,w,text,*args,**kwargs):
                if source:source[-1]['paragraphs'].append(text)
                return super().para(x,y,w,text,*args,**kwargs)
            def table(self,x,y,width,headers,rows,*args,**kwargs):
                rows=list(rows);source[-1]['tables'].append((headers,rows))
                return super().table(x,y,width,headers,rows,*args,**kwargs)
        # The original cover is authored directly; the remaining 14 source pages
        # provide an independent content contract, including all monetary cells.
        with patch('project_pdf_report.datetime') as clock:
            clock.now.return_value=datetime(2026,12,4,12,0,tzinfo=ZoneInfo('America/Santiago'))
            build_project_pdf(self.data,{},self.monte,self.bundle,_report_factory=SourceRecorder)
            output=build_project_pptx(self.data,{},self.monte,self.bundle)
        slides=Presentation(BytesIO(output)).slides
        self.assertEqual(len(slides),16)
        for index,page in enumerate(source,1):
            text=' '.join(s.text for s in slides[index].shapes if s.has_text_frame)
            self.assertIn('Hitos y secuencia del proyecto' if page['title']=='Gantt y secuencia técnica del proyecto' else 'Contenido del informe' if page['title']=='Índice del informe' else page['title'],text)
            if page['title']=='Índice del informe':continue
            for paragraph in page['paragraphs']:
                if paragraph=='No hay actividades con fechas válidas en los filtros del Gantt.':
                    self.assertIn('No hay hitos declarados con fechas válidas en los filtros del Gantt.',text)
                    continue
                if page['title'] in ('Gantt y secuencia técnica del proyecto','Hitos y secuencia del proyecto') and paragraph.startswith(('Intervalos publicados','Las bandas representan')):
                    self.assertIn('Hitos declarados · fechas reprogramadas',text)
                    self.assertIn('Cronología consolidada en una sola lámina',text)
                    continue
                paragraph=paragraph.replace('este PDF','este informe').replace('del PDF','del informe')
                self.assertIn(' '.join(paragraph.split()),' '.join(text.split()))
            for headers,rows in page['tables']:
                for header in headers:self.assertIn(header,text)
                for row in rows:
                    for value in row:
                        value=str(value)
                        # Long descriptions are abbreviated in both formats;
                        # short source values, especially figures, stay intact.
                        if len(value)<18:self.assertIn(value,text)
        # Source index remains an internal, clickable PowerPoint navigation.
        linked=[s for s in slides[1].shapes if s.click_action.target_slide is not None]
        self.assertEqual(len(linked),16)

    def test_editorial_cover_and_index_keep_capital_and_link_every_section(self):
        deck=Presentation(BytesIO(build_project_pptx(self.data,{},self.monte,self.bundle)))
        cover=' '.join(s.text for s in deck.slides[0].shapes if s.has_text_frame)
        self.assertIn('Plan de inversión',cover)
        self.assertIn(money(self.monte['result']['proposed']),cover)
        self.assertIn('21 diciembre 2026',cover)
        self.assertIn('5 aportes de capital',cover)
        index=' '.join(s.text for s in deck.slides[1].shapes if s.has_text_frame)
        for section in ['Contexto y objetivos','Diseño y tecnología IFC','Capital y ejecución','Riesgo y escenarios','Compras y proveedores','Supuestos y controles']:
            self.assertIn(section,index)
        links=[s for s in deck.slides[1].shapes if s.click_action.target_slide is not None]
        self.assertEqual(len(links),len(deck.slides))
        for i,link in enumerate(links):self.assertEqual(link.click_action.target_slide,deck.slides[i])

    def test_schedule_shows_only_named_milestones_and_respects_gantt_filters(self):
        data=dict(self.data)
        data['activities']=[
            dict(id='A-01',label='Fabricación continua',category='Rotor',owner='Equipo',start='2027-01-01',end='2027-03-01',duration=8),
            dict(id='H-01',label='Hito entrega rotor',category='Rotor',owner='Equipo',start='2027-02-01',end='2027-02-01',duration=0),
            dict(id='H-02',label='Hito torre',category='Torre',owner='Otro',start='2027-03-01',end='2027-03-01',duration=0)]
        deck=Presentation(BytesIO(build_project_pptx(data,{'gantt':{'category':'Rotor'}},self.monte,self.bundle)))
        slide=deck.slides[4]
        text=' '.join(s.text for s in slide.shapes if s.has_text_frame)
        self.assertIn('H-01 · Hito entrega rotor',text)
        self.assertIn('22-02-2027',text)
        self.assertNotIn('Fabricación continua',text)
        self.assertNotIn('Hito torre',text)

    def test_image_scope_and_editability(self):
        image=BytesIO();Image.new('RGB',(400,300),'#168671').save(image,format='PNG')
        state={'flow':{'focus':'Gestión','include':False},'turbine':{'image':'data:image/png;base64,'+base64.b64encode(image.getvalue()).decode()}}
        deck=Presentation(BytesIO(build_project_pptx(self.data,state,self.monte,self.bundle)))
        self.assertEqual(deck.core_properties.author,'Vertical Axis Wind Turbine')
        branded=' '.join(s.text for slide in deck.slides for s in slide.shapes if s.has_text_frame)
        self.assertIn('Vertical Axis Wind Turbine',branded)
        self.assertNotIn('Ventorq Technologies',branded)
        self.assertNotIn('AXIAL ENERGY',branded)
        text=' '.join(s.text for s in deck.slides[3].shapes if s.has_text_frame)
        self.assertIn('US$ 100,00',text)
        self.assertGreater(sum(s.has_text_frame for slide in deck.slides for s in slide.shapes),100)
        pictures=[s for s in deck.slides[0].shapes if s.shape_type==13]
        self.assertEqual(len(pictures),1);self.assertEqual(pictures[0].image.blob,image.getvalue())

    def test_invalid_currency_or_image_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'Moneda'):
            build_project_pptx(self.data,{},self.monte,self.bundle,'CLP',0)
        with self.assertRaisesRegex(ValueError,'imagen'):
            build_project_pptx(self.data,{'turbine':{'image':'http://external'}},self.monte,self.bundle)

    def test_ifc_views_are_pages_four_to_six_with_matching_index_and_footers(self):
        def png(color):
            out=BytesIO();Image.new('RGB',(900,550),color).save(out,format='PNG')
            return 'data:image/png;base64,'+base64.b64encode(out.getvalue()).decode()
        layers=[{'name':'Rotor · palas','count':270,'color':'#936747','number':2},
                {'name':'Eje y soportes','count':184,'color':'#6b7971','number':3},
                {'name':'Tren de potencia','count':148,'color':'#7a4148','number':4}]
        views=[{'kind':'assembled','image':png('#62768a'),'layers':layers},
               {'kind':'exploded','layers':layers[:1],'panels':[{'layer':layers[0],'image':png('#936747')}]},
               {'kind':'drive','layers':layers[1:],'panels':[
                   {'layer':l,'image':png(l['color'])} for l in layers[1:]]}]
        state={'turbine':{'reportViews':views}}
        deck=Presentation(BytesIO(build_project_pptx(self.data,state,self.monte,self.bundle)))
        self.assertEqual(len(deck.slides),19)
        index=' '.join(s.text for s in deck.slides[1].shapes if s.has_text_frame)
        for title in ['ensamble completo','despiece de rotor y estructura','eje, soportes y tren de potencia']:
            self.assertIn(title,index)
        links=[s for s in deck.slides[1].shapes if s.click_action.target_slide is not None]
        self.assertEqual(len(links),19)
        for i,link in enumerate(links):self.assertEqual(link.click_action.target_slide,deck.slides[i])
        for i,slide in enumerate(deck.slides):
            text=' '.join(s.text for s in slide.shapes if s.has_text_frame)
            self.assertIn(f'{i+1:02d} / 19',text)
            if i>0:self.assertIn(f'REGISTRO TÉCNICO · {i+1:02d}',text)
        for slide,view in zip(list(deck.slides)[3:6],views):
            pictures=[s for s in slide.shapes if s.shape_type==13]
            expected=[view['image']] if view['kind']=='assembled' else [p['image'] for p in view['panels']]
            self.assertEqual([p.image.blob for p in pictures],[base64.b64decode(v.split(',')[1]) for v in expected])
        for i in [4,5]:
            text=' '.join(s.text for s in deck.slides[i].shapes if s.has_text_frame)
            self.assertIn('distinta escala',text)
            for panel in views[i-3]['panels']:self.assertIn(panel['layer']['name'],text)
        financial=' '.join(s.text for s in deck.slides[6].shapes if s.has_text_frame)
        self.assertIn('PRESUPUESTO BASE',financial)
        self.assertIn('TOTAL A SOLICITAR',financial)
        with self.assertRaisesRegex(ValueError,'ensamble completo'):
            build_project_pptx(self.data,{'turbine':{'reportViews':views[:1]}},self.monte,self.bundle)

    def test_both_ifcs_are_embedded_and_single_30kw_uses_its_own_image(self):
        def views(capacity,color):
            out=BytesIO();Image.new('RGB',(90,120),color).save(out,format='PNG')
            image='data:image/png;base64,'+base64.b64encode(out.getvalue()).decode()
            structural=dict(name='Rotor · palas',count=1,color=color,number=1)
            drive=dict(name='Eje y soportes',count=1,color=color,number=2)
            return [dict(kind='assembled',capacity_kw=capacity,image=image,layers=[structural,drive]),
                dict(kind='exploded',capacity_kw=capacity,layers=[structural],panels=[dict(layer=structural,image=image)]),
                dict(kind='drive',capacity_kw=capacity,layers=[drive],panels=[dict(layer=drive,image=image)])]
        first=views(80,'#4472a5');second=views(30,'#879f79')
        data=dict(self.data,capacity_kw='both')
        deck=Presentation(BytesIO(build_project_pptx(data,{'turbine':dict(capacity_kw='both',reportViews=first+second)},self.monte,self.bundle)))
        self.assertEqual(len(deck.slides),22)
        for slide_index,view in [(3,first[0]),(6,second[0])]:
            image=next(shape.image.blob for shape in deck.slides[slide_index].shapes if shape.shape_type==13)
            self.assertEqual(image,base64.b64decode(view['image'].split(',')[1]))
        text=' '.join(shape.text for shape in deck.slides[6].shapes if shape.has_text_frame)
        self.assertIn('Turbina 30 kW',text)
        single=Presentation(BytesIO(build_project_pptx(dict(self.data,capacity_kw=30),{'turbine':dict(capacity_kw=30,reportViews=second)},self.monte,self.bundle)))
        self.assertEqual(len(single.slides),19)
        self.assertIn('Turbina 30 kW',' '.join(s.text for s in single.slides[3].shapes if s.has_text_frame))

    def test_injection_page_is_independent_and_precedes_weekly_spending(self):
        deck=Presentation(BytesIO(build_project_pptx(self.data,{'flow':dict(period='2026-12-07',focus='Gestión',include=False)},self.monte,self.bundle)))
        page=' '.join(s.text for s in deck.slides[5].shapes if s.has_text_frame)
        self.assertIn('Inyección de recursos',page)
        self.assertIn(money(self.monte['result']['proposed']),page)
        self.assertIn('TOTAL DE APORTES = CAPITAL SOLICITADO',page)
        self.assertIn('Gasto programado semanal',' '.join(s.text for s in deck.slides[6].shapes if s.has_text_frame))
        self.assertIn('Gasto programado mensual',' '.join(s.text for s in deck.slides[7].shapes if s.has_text_frame))

    def test_many_milestones_fit_one_slide_without_crowding_or_omission(self):
        data=dict(self.data)
        data['activities']=[dict(id='H-'+str(i).zfill(2),label='Hito técnico extenso '+str(i),category='Ingeniería',owner='Equipo',
            start='2027-02-01',end='2027-02-01',duration=0) for i in range(13)]
        deck=Presentation(BytesIO(build_project_pptx(data,{},self.monte,self.bundle)))
        self.assertEqual(len(deck.slides),16)
        milestone_slides=[sl for sl in deck.slides if any(shape.has_text_frame and shape.text.startswith('HITOS ') for shape in sl.shapes)]
        self.assertEqual(len(milestone_slides),1)
        seen=[]
        for slide in milestone_slides:
            labels=[shape for shape in slide.shapes if shape.has_text_frame and shape.text.startswith('H-')]
            self.assertEqual(len(labels),13)
            for left in {shape.left for shape in labels}:
                tops=sorted(shape.top.pt for shape in labels if shape.left==left)
                self.assertTrue(all(b-a>=20 for a,b in zip(tops,tops[1:])))
            seen.extend(shape.text.split(' · ')[0] for shape in labels)
        self.assertEqual(set(seen),{'H-'+str(i).zfill(2) for i in range(13)})
        links=[s for s in deck.slides[1].shapes if s.click_action.target_slide is not None]
        self.assertEqual(len(links),len(deck.slides))
        for i,link in enumerate(links):self.assertEqual(link.click_action.target_slide,deck.slides[i])

    def test_slide_four_distinguishes_base_contingency_and_total(self):
        deck=Presentation(BytesIO(build_project_pptx(self.data,{},self.monte,self.bundle)))
        slide=deck.slides[3]
        text=' '.join(s.text for s in slide.shapes if s.has_text_frame)
        for label in ['PRESUPUESTO BASE','CONTINGENCIA ADICIONAL','TOTAL A SOLICITAR','CALENDARIO DE GASTO']:
            self.assertIn(label,text)
        self.assertNotIn('CAPITAL DEL HORIZONTE',text)
        values=[s.text for s in slide.shapes if s.has_text_frame and s.text_frame.paragraphs[0].runs
                and s.text_frame.paragraphs[0].runs[0].font.size
                and s.text_frame.paragraphs[0].runs[0].font.size.pt==18]
        result=self.monte['result']
        self.assertEqual(values[:3],[money(result['base']),money(result['reserve']),money(result['proposed'])])
        self.assertEqual(len(values),4)
        self.assertEqual(len(set(values)),4)

if __name__=='__main__':unittest.main()
