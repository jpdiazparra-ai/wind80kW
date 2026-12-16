"""Ten-slide, editable executive export of the live BLOQUE 2 · SUB BLOQUE 2 model.

The Python backend is deliberately self-contained for the deployed Streamlit app.
All monetary model inputs are USD; CLP conversion happens only at this boundary.
"""
from io import BytesIO
import math

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt
from pptx.oxml.ns import qn
import streamlit as st

from project_report_style import PPTX_COMPANY as COMPANY, INK, ACCENT, MUTED, LINE, PALE, PAPER

COLORS = [INK, ACCENT, '#62768A', '#6B7971']


def build_valuation80_pptx(model, currency='USD', fx=980.):
    if currency not in ('USD', 'CLP') or not math.isfinite(fx) or fx <= 0:
        raise ValueError('Moneda o tipo de cambio inválidos.')
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    deck.core_properties.author = COMPANY
    deck.core_properties.title = 'Caso de inversión · 80 kW · BLOQUE 2 · SUB BLOQUE 2'
    s, a, e = model['scalars'], model['annual'], model['evaluation']
    p = e['projection']
    multiplier = fx if currency == 'CLP' else 1
    prefix = 'US$ ' if currency == 'USD' else 'CLP '
    def num(v, decimals=0):
        return f'{v:,.{decimals}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    def money(v):
        return prefix + num(v * multiplier) if math.isfinite(float(v)) else 'Sin informar'
    def pct(v):
        return num(v * 100, 1) + ' %' if math.isfinite(float(v)) else 'Sin informar'
    def rect(sl, x, y, w, h, fill):
        sh = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        sh.fill.solid(); sh.fill.fore_color.rgb = RGBColor.from_string(fill.lstrip('#'))
        sh.line.fill.background()
        style = sh._element.find(qn('p:style'))
        if style is not None: sh._element.remove(style)
        return sh
    def text(sl, x, y, w, h, value, size=16, color=INK, bold=False):
        sh = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = sh.text_frame; tf.word_wrap = True
        tf.margin_left = tf.margin_right = 0
        tf.margin_top = tf.margin_bottom = 0
        for i, line in enumerate(str(value).split('\n')):
            par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            par.text = line; par.font.name = 'Aptos'; par.font.size = Pt(size)
            par.font.bold = bold; par.font.color.rgb = RGBColor.from_string(color.lstrip('#'))
            par.space_after = Pt(8)
        return sh
    def slide(title, subtitle, source):
        sl = deck.slides.add_slide(deck.slide_layouts[6])
        sl.background.fill.solid(); sl.background.fill.fore_color.rgb = RGBColor.from_string(PAPER[1:])
        text(sl, .5, .26, 11, .25, COMPANY + '  /  INGENIERÍA E INVERSIÓN  /  80 kW', 10, MUTED, True)
        text(sl, .5, .8, 12.3, .65, title, 28, INK, True)
        text(sl, .5, 1.55, 12.2, .55, subtitle, 13, MUTED)
        rect(sl, .5, 2.17, .85, .04, ACCENT)
        rect(sl, .5, 6.93, 12.3, .012, LINE)
        text(sl, .5, 7.04, 11.8, .25, source + ' · Consulta: ' + str(model['fetched_at']), 8, MUTED)
        text(sl, 12.15, 7.02, .65, .25, f'{len(deck.slides):02d} / 10', 9, MUTED)
        return sl
    def note(sl, value):
        text(sl, .6, 6.27, 12.05, .55, value, 11, MUTED)
    def kpis(sl, items, y=2.5):
        w = 12.25 / len(items)
        for i, (label, value, detail) in enumerate(items):
            x = .5 + i*w
            rect(sl, x, y, w-.15, 1.12, PALE)
            text(sl, x+.15, y+.12, w-.45, .24, label, 10, MUTED, True)
            text(sl, x+.15, y+.42, w-.45, .4, value, 23, INK, True)
            text(sl, x+.15, y+.88, w-.45, .22, detail, 9, MUTED)
    def table(sl, headers, rows, x=.6, y=3.95, w=12.1, h=2.0, widths=None):
        tbl = sl.shapes.add_table(len(rows)+1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h)).table
        if widths:
            for col, width in zip(tbl.columns, widths):col.width = Inches(w*width)
        for i, row in enumerate([headers, *rows]):
            for j, value in enumerate(row):
                cell = tbl.cell(i,j); cell.text = str(value)
                cell.fill.solid(); cell.fill.fore_color.rgb = RGBColor.from_string((INK if i == 0 else PAPER if i%2 == 0 else PALE)[1:])
                cell.margin_top = cell.margin_bottom = Inches(.06)
                for par in cell.text_frame.paragraphs:
                    par.font.name = 'Aptos'; par.font.size = Pt(11)
                    par.font.bold = i == 0
                    par.font.color.rgb = RGBColor.from_string(('FFFFFF' if i == 0 else INK[1:]))
    def chart(sl, labels, series, x=.65, y=2.5, w=12, h=3.5, line=False, monetary=True):
        data = CategoryChartData(); data.categories = [str(v) for v in labels]
        scale = 1e6 if currency == 'CLP' else 1e3
        for name, vals in series:
            data.add_series(name, [None if not math.isfinite(float(v)) else float(v)*multiplier/scale if monetary else float(v) for v in vals])
        c = sl.shapes.add_chart(XL_CHART_TYPE.LINE if line else XL_CHART_TYPE.COLUMN_CLUSTERED,
            Inches(x), Inches(y), Inches(w), Inches(h), data).chart
        c.has_legend = True; c.legend.position = XL_LEGEND_POSITION.BOTTOM
        c.legend.include_in_layout = False; c.legend.font.size = Pt(11)
        for axis in (c.category_axis, c.value_axis):
            axis.tick_labels.font.name = 'Aptos'; axis.tick_labels.font.size = Pt(10)
        c.value_axis.tick_labels.number_format = '#,##0.0'
        c.value_axis.has_title = True
        c.value_axis.axis_title.text_frame.text = ('Millones de CLP' if currency == 'CLP' else 'Miles de USD') if monetary else 'Equipos'
        for i, series_item in enumerate(c.series):
            col = RGBColor.from_string(COLORS[i%len(COLORS)][1:])
            series_item.format.line.color.rgb = col
            if not line:series_item.format.fill.solid(); series_item.format.fill.fore_color.rgb = col
        return c

    sl = slide('Una lectura integral del caso de 80 kW',
        'Evaluación, inversión y socios, resultados, caja e industrialización', 'BLOQUE 2 · SUB BLOQUE 2 · modelo exclusivo 80 kW')
    rect(sl, .5, 2.45, 8.15, 3.5, INK)
    text(sl, .8, 2.8, 7.4, .3, 'CASO DE INVERSIÓN', 12, '#C8C0B4', True)
    text(sl, .8, 3.35, 7.3, 1.2, 'Del valor económico\na la capacidad de ejecutar', 29, '#FFFFFF', True)
    text(sl, .8, 5.1, 7.2, .5, 'Escenario: '+model['scenario']+' · Producción: '+model['production'], 14, '#C8C0B4')
    text(sl, 9, 2.8, 3.7, .3, 'MARCO DE LECTURA', 11, ACCENT, True)
    text(sl, 9, 3.4, 3.7, 2.4, '80 kW\n10 años de operación\nMoneda: '+currency+'\nEstado del aporte: '+model['status'], 19)
    note(sl, 'Cifras del modelo publicado. Proyecciones y aportes propuestos no acreditan ejecución ni fondos recibidos.')

    sl = slide('Índice · del diagnóstico a la decisión', 'Una secuencia para entender qué vale el caso, cómo se financia y qué exige ejecutarlo.', 'Guía de lectura')
    for i, (n, title, detail) in enumerate([
        ('03','Evaluación','Rentabilidad, DCF y dependencia del terminal.'),
        ('04','Inversión y socios','Aporte primario, pago secundario y propiedad.'),
        ('05','Resultados','Ventas, EBITDA y flujo operativo.'),
        ('06','Caja','Arranque, puente y reserva objetivo.'),
        ('07','Fabricación','Demanda, capacidad y entregas.'),
        ('08','Activos','Aportes en especie, stock y preoperacionales.'),
        ('09','Desarrollo','Fases, responsables y entregables.'),
        ('10','Decisión y controles','Condiciones publicadas y verificaciones pendientes.')]):
        col, row = divmod(i,4); x = .65+col*6.2; y = 2.5+row*.84
        text(sl,x,y,.5,.35,n,18,ACCENT,True)
        text(sl,x+.65,y,5,.3,title,17,INK,True)
        text(sl,x+.65,y+.35,5,.4,detail,12,MUTED)
    note(sl,'El valor patrimonial, el precio negociado, el aporte de efectivo y los activos aportados se presentan por separado.')

    sl = slide('Evaluación · valor y rentabilidad tienen bases distintas', 'El DCF incorpora terminal; los VAN y la TIR aquí señalados lo excluyen.', '00 Evaluación · 03 Supuestos · 04 Resultados')
    kpis(sl,[('DCF ANTES DEL APORTE',money(s['dcf']),'No incluye fondos nuevos'),('TIR ECONÓMICA SIN TERMINAL',pct(s['irr_economic']),'Incluye activos aportados'),('PESO DEL VALOR TERMINAL',pct(s['terminal_weight']),'Sobre el valor operativo')])
    table(sl,['Indicador','Valor','Lectura'],[
        ['VAN operativo sin terminal',money(s['npv_cash']),'Valor presente de flujos explícitos'],
        ['VAN económico sin terminal',money(s['npv_economic']),'Considera activos aportados'],
        ['Tasa de descuento / crecimiento',pct(s['rate'])+' / '+pct(s['growth']),'Supuestos del valor terminal'],
        ['Precio patrimonial previo negociado',money(s['pre_money']),'Precio de la operación; distinto del DCF']], widths=[.38,.25,.37])
    note(sl,'Un mayor peso del terminal exige revisar las hipótesis de continuidad. Fecha base DCF: '+str(s['valuation_date'])+'.')

    sl = slide('Inversión y socios · separar el destino de cada pago', 'El aporte primario entra a la empresa; el pago secundario corresponde a los accionistas vendedores.', '02 Inversión y socios · 00 Evaluación')
    kpis(sl,[('PAGO TOTAL DEL INVERSIONISTA',money(s['investment_total']),'Primario + secundario'),('APORTE PRIMARIO',money(s['primary']),'Capital para la empresa'),('PAGO SECUNDARIO',money(s['secondary']),'Compra de acciones existentes')])
    table(sl,['Estructura de propiedad','Participación','Valor de referencia'],[
        ['Inversionista · participación final',pct(s['investor_share']),'Emisión nueva + compra secundaria'],
        ['Por emisión de acciones nuevas',pct(s['primary_share']),'Precio previo: '+money(s['pre_money'])],
        ['Por compra a fundadores',pct(s['secondary_share']),'Precio posterior: '+money(s['post_money'])],
        ['Accionistas actuales · participación final',pct(s['founder_share']),'Estado: '+model['status']]],widths=[.43,.18,.39])
    note(sl,'El pago secundario no financia la operación. Aporte publicado para '+str(e['funding_date'])+'; confirmar cierre y disponibilidad efectiva.')

    sl = slide('Resultados · las entregas sostienen ventas y EBITDA', 'Primeros cinco años publicados en 00 Evaluación; cifras de actividad proyectada.', '00 Evaluación · 04 Resultados · 08 Gastos operativos')
    chart(sl,p['Año'],[('Ventas netas',p['sales']),('EBITDA',p['ebitda'])],w=7.9,h=3.5)
    text(sl,9,2.65,3.7,.3,'PRIMER AÑO OPERATIVO',11,ACCENT,True)
    text(sl,9,3.12,3.7,2.7,'Ventas: '+money(s['sales_y1'])+'\nEBITDA: '+money(s['ebitda_y1'])+'\nMargen: '+pct(s['ebitda_margin_y1'])+'\nOPEX: '+money(a.loc[a['Año modelo'].eq(1),'opex'].iloc[0]),17)
    note(sl,'Flujo libre del año 1: '+money(s['fcff_y1'])+'. Incorpora CAPEX, capital de trabajo, IVA y anticipos; difiere del EBITDA.')

    sl = slide('Caja · el aporte debe cubrir arranque y liquidez', 'Los saldos de cierre no se suman entre años. El puente publicado es una necesidad teórica de financiamiento.', '00 Evaluación · 02 Inversión y socios · 06 Caja mensual')
    kpis(sl,[('CONSUMO NETO DE ARRANQUE',money(s['cash_required']),'Año 0 · neto de anticipos'),('PUENTE TEÓRICO MÁXIMO',money(s['bridge']),'Financiamiento por conseguir'),('BRECHA PARA CAJA OBJETIVO',money(s['cash_gap']),'Adicional tras aporte y puente')])
    chart(sl,p['Año'],[('Flujo libre anual',p['fcff']),('Caja libre al cierre',p['cash_free'])],y=3.85,h=2.3,line=True)
    note(sl,'Caja libre al cierre del año 0: '+money(s['cash_y0'])+' · Caja objetivo: '+money(s['cash_target'])+'. Los anticipos son obligaciones de entrega.')

    sl = slide('Fabricación · contrastar demanda, capacidad y entregas', 'El modo de producción publicado es '+model['production']+'. La capacidad condiciona la trayectoria comercial.', '00 Evaluación · 07 Ventas y producción')
    chart(sl,p['Año'],[('Demanda',p['demand_80']),('Capacidad propia',p['capacity']),('Entregas',p['units_80'])],w=7.9,h=3.5,monetary=False)
    table(sl,['Año','Externa','Sin atender'],[[r['Año'],num(r['external']),num(r['unserved'])] for _,r in p.iterrows()],x=9,y=2.65,w=3.7,h=2.9)
    note(sl,'Equipos externos y demanda sin atender proceden de la fuente. Validar costo, calidad y disponibilidad de terceros antes de comprometer entregas.')

    sl = slide('Activos · inversión económica y efectivo son distintos', 'Los activos aportados en especie no ingresan como efectivo a la empresa.', '09 Activos y arranque')
    kpis(sl,[('INVERSIÓN ECONÓMICA DE ARRANQUE',money(s['economic_investment']),'Activos + preoperacionales + inventario'),('ACTIVOS APORTADOS EN ESPECIE',money(s['assets_in_kind']),'Aporte patrimonial sin entrada de caja')])
    table(sl,['Componente de arranque','Importe','Tratamiento'],[
        ['Desarrollo y preoperacionales',money(s['preop']),'Incluye presupuesto de hitos'],
        ['Stock inicial de producción',money(s['production_stock']),'Parte del inventario inicial'],
        ['Reserva de repuestos de planta',money(s['plant_spares']),'Parte del inventario inicial'],
        ['Inventario inicial total',money(s['spares']),'Stock + repuestos; subtotal, no suma adicional']],widths=[.4,.25,.35])
    note(sl,'El capital de trabajo histórico es solo referencia. Los hitos de desarrollo no se agregan otra vez a preoperacionales.')

    sl = slide('Desarrollo · presupuesto vinculado a hitos y responsables', 'Distribución base provisional incluida en CAP-001 y CAP-002 de la fuente.', '09 Activos y arranque · desarrollo industrial')
    d = model['development']
    rows = [[str(r['Fase']),str(r['Responsable']),str(r['Hito y entregable']),money(r['USD base'])] for _,r in d.iterrows()]
    # Keep every published phase readable, continuing in parallel columns if needed.
    if len(rows)>10:
        grouped=d.groupby(['Fase','Responsable'],sort=False,dropna=False)['USD base'].sum(min_count=1)
        rows=[[str(f),str(r),'Detalle de entregables en 09 Activos y arranque',money(v)] for (f,r),v in grouped.items()]
    if len(rows)>10:
        raise ValueError('El detalle de desarrollo supera la capacidad de una lámina; ajustar el diseño antes de exportar.')
    table(sl,['Fase','Responsable','Hito / entregable','Presupuesto base'],rows,y=2.5,h=3.5,widths=[.15,.2,.46,.19])
    note(sl,'Asignación base de desarrollo: '+money(d['USD base'].sum(min_count=1))+'. Incluida en preoperacionales; no es un desembolso adicional ni acredita cumplimiento.')

    sl = slide('Decisión · cerrar condiciones y controles antes de invertir', 'La lectura financiera se completa al verificar las condiciones de ejecución y la disponibilidad de fondos.', '00 Evaluación · 10 Controles · conciliaciones de la aplicación')
    conditions=e['conditions']
    table(sl,['Condición publicada','Estado en la fuente'],[[r['Condición'],r['Estado publicado']] for _,r in conditions.iterrows()],y=2.5,h=1.65,widths=[.4,.6])
    checks=model['checks']; issues=checks.loc[~checks['Estado'].eq('Conciliado')]
    text(sl,.65,4.45,5.8,.4,'VERIFICACIÓN DEL MODELO',13,ACCENT,True)
    text(sl,.65,4.95,5.8,1.1,f'{len(issues)} conciliaciones por revisar de {len(checks)}.\n{len(model["pending"])} controles publicados pendientes.\n{len(model["formula_errors"])} errores de fórmula detectados.',15)
    text(sl,7,4.45,5.7,.4,'PRÓXIMOS ACUERDOS',13,ACCENT,True)
    text(sl,7,4.95,5.7,1.1,'Confirmar términos del aporte y caja objetivo.\nValidar fabricación, anticipos e hitos.\nResolver los controles indicados en la aplicación.',15)
    source=text(sl,.65,6.35,12,.35,'Consultar modelo publicado · Moneda '+currency+' · TC de presentación '+num(fx,2)+' CLP/USD.',11,MUTED)
    if model.get('source_url'):
        source.text_frame.paragraphs[0].runs[0].hyperlink.address=model['source_url']+'html'
    assert len(deck.slides) == 10
    out=BytesIO(); deck.save(out); return out.getvalue()


@st.cache_data(ttl=60, max_entries=4, show_spinner=False)
def valuation80_pptx_payload(model, currency, fx, layout_version=2):
    return build_valuation80_pptx(model,currency,fx)
