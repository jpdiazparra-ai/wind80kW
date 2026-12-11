"""Ventorq Technologies: graphite, warm paper and restrained copper accents."""
from project_category_colors import normalize_category

COMPANY='Ventorq Technologies'
PPTX_COMPANY='Vertical Axis Wind Turbine'
INK='#262A2D'
SECONDARY='#545B62'
ACCENT='#936747'
MUTED='#77766F'
LINE='#D8D3CB'
PALE='#F3F0EA'
PAPER='#FBFAF7'
BAND='#F8F6F2'
MASTHEAD='#232729'
MASTHEAD_MUTED='#C8C0B4'
CATEGORY_COLORS={
    'Gestión':'#3F4347','Ingeniería':'#62768A','Obra civil':'#70705B',
    'Permisos y seguros':'#8B8277','Modelos para moldes':'#B29B77',
    'Compras':'#7A4148','Moldes':'#936747','Eléctrico y conexión':'#A28246',
    'Fabricación metálica':'#576B79','Infusión y terminación de palas':'#9A604C',
    'Montaje en fábrica y FAT':'#665347','Pruebas y puesta en marcha':'#6B7971',
    'Transporte y montaje en sitio':'#6D5C70','Contingencia':'#997A78',
}


def category_color(name):
    key=normalize_category(name)
    return next((v for k,v in CATEGORY_COLORS.items() if normalize_category(k)==key),'#77766F')
