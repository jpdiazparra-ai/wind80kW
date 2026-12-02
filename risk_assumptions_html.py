"""Readable, unit-labelled assumptions for standalone risk exports."""
from dataclasses import asdict,is_dataclass
from html import escape
from numbers import Real

STYLE='''<style>
.assumptions-panel{margin:20px 0;border:1px solid #dce7eb;border-radius:8px;overflow:hidden;background:#fff}.assumptions-heading{padding:15px 18px;background:#f2f7f6;border-bottom:1px solid #e0e9eb}.assumptions-heading h3{font-size:16px;color:#254b65;margin:0;font-weight:650}.assumptions-heading p{font-size:11px;color:#7b939d;margin:6px 0 0}.assumptions-block{padding:15px 18px}.assumptions-block+.assumptions-block{border-top:1px solid #e5ecef}.assumptions-block h4{font-size:12px;margin:0 0 12px;color:#4b6d79}.assumptions-scroll{overflow:auto}.assumptions-panel table{width:100%;border-collapse:collapse;font-size:12px}.assumptions-panel th,.assumptions-panel td{padding:10px 12px;border-bottom:1px solid #e6edef;text-align:left!important;line-height:1.65}.assumptions-panel th{background:#f6f9f9;font-size:10px;color:#77909b;font-weight:650}.assumptions-panel td.value{text-align:right!important;white-space:nowrap;font-variant-numeric:tabular-nums}.assumptions-panel tr:last-child td{border-bottom:0}.assumptions-panel .assumptions-caption{font-size:11px;line-height:1.7;color:#7f959e;margin:9px 0 0}@media(max-width:650px){.assumptions-block,.assumptions-heading{padding:13px}.assumptions-panel td,.assumptions-panel th{padding:9px;font-size:11px}}
</style>'''
LABELS={'preset':'Escenario de riesgo','samples':'Número de simulaciones / muestras','confidence':'Percentil de planificación','seed':'Semilla reproducible','origin':'Origen de los supuestos','selected':'Escenario o variable seleccionada',
'incident_probability':'Probabilidad de imprevisto','delay_probability':'Probabilidad de retraso por partida','max_delay':'Retraso máximo','delay_cost':'Costo adicional por mes de retraso',
'Evaluaciones':'Evaluaciones del modelo','Bootstrap':'Remuestreos bootstrap','Muestras base':'Muestras base Sobol','Semilla':'Semilla reproducible'}


def number(value):
    return f'{float(value):,.2f}'.replace(',','_').replace('.',',').replace('_','.')


def value_text(key,value):
    if value is None:return 'Sin informar'
    if isinstance(value,Real):
        if key in ('confidence','Percentil del plan'):return 'P'+str(int(value))
        if key in ('incident_probability','delay_probability','delay_cost'):return number(value)+' %'
        if key=='max_delay':return str(int(value))+' meses'
        if key in ('samples','seed','Semilla','Evaluaciones','Muestras base','Bootstrap'):return f'{int(value):,}'.replace(',','.')
        return number(value)
    return str(value)


def _table(headers,rows):
    return '<div class="assumptions-scroll"><table><thead><tr>'+''.join('<th>'+escape(str(h))+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td'+(' class="value"' if i else '')+'>'+escape(str(v))+'</td>' for i,v in enumerate(row))+'</tr>' for row in rows)+'</tbody></table></div>'


def assumptions_html(method,config,include_style=True):
    config=asdict(config) if is_dataclass(config) else dict(config)
    settings=config.get('settings',config.get('Distribuciones'))
    if settings is None and 'overrun' in config:
        settings=config;config={}
    if is_dataclass(settings):settings=asdict(settings)
    title='<div class="assumptions-heading"><h3>'+escape(method)+'</h3><p>Valores utilizados en el cálculo · supuestos exploratorios editables.</p></div>'
    blocks=[]
    metadata=[(LABELS.get(k,k),value_text(k,v)) for k,v in config.items() if k not in ('settings','Distribuciones') and not isinstance(v,(dict,list,tuple))]
    if metadata:blocks.append('<div class="assumptions-block">'+_table(['Configuración','Valor aplicado'],metadata)+'</div>')
    if settings:
        triangular=[]
        for key,label in [('overrun','Sobrecosto sobre la base'),('incident','Impacto si ocurre un imprevisto')]:
            if key in settings:triangular.append([label,*[number(v)+' %' for v in settings[key]]])
        if triangular:blocks.append('<div class="assumptions-block"><h4>Distribuciones triangulares</h4>'+_table(['Riesgo','Mínimo','Más probable','Máximo'],triangular)+'<p class="assumptions-caption">Los impactos porcentuales se aplican sobre la base calendarizada; el imprevisto se activa con la probabilidad indicada.</p></div>')
        controls=[(LABELS.get(k,k),value_text(k,v)) for k,v in settings.items() if k not in ('overrun','incident')]
        if controls:blocks.append('<div class="assumptions-block"><h4>Probabilidades y retrasos</h4>'+_table(['Parámetro','Valor aplicado'],controls)+'</div>')
    for key,items in config.items():
        if key in ('settings','Distribuciones'):continue
        if isinstance(items,(list,tuple)) and items and all(isinstance(v,dict) for v in items):
            columns=list(dict.fromkeys(k for row in items for k in row))
            rows=[[value_text(c,row.get(c)) for c in columns] for row in items]
            label={'cases':'Escenarios de estrés','Escenarios':'Escenarios de estrés','ranges':'Rangos de sensibilidad','Rangos':'Rangos de sensibilidad'}.get(key,key)
            blocks.append('<div class="assumptions-block"><h4>'+escape(label)+'</h4>'+_table(columns,rows)+'</div>')
    return (STYLE if include_style else '')+'<div class="assumptions-panel">'+title+''.join(blocks)+'</div>'


def assumptions_collection_html(configs):
    return STYLE+''.join(assumptions_html(method,config,include_style=False) for method,config in configs.items())
