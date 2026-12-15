"""Published investment workbooks, selected without scaling or mixing projects."""
SOURCE_80 = 'https://docs.google.com/spreadsheets/d/e/2PACX-1vR_Clz166ew2JTzt7IDNy6bjgsgvSMDpXYWCv4EWU8i5ljktveNDoSDjdf9qSgXNZL8lRT2zh6TuPuC/pub?output=csv'
SOURCE_30 = 'https://docs.google.com/spreadsheets/d/e/2PACX-1vTidGHWefW56TJH7J1WmjmYlMj7L0pddn-uf-5Pc71HMXGJpALJYxT_a-DiipgJig/pub?output=csv'
PROJECT_SOURCES = {'80 kW': SOURCE_80, '30 kW': SOURCE_30}


def project_capacity(data):
    value = data.get('capacity_kw', 80)
    if value not in (80, 30, 'both'):
        raise ValueError('Selecciona 80 kW, 30 kW o Ambos.')
    return value if value=='both' else int(value)


def project_label(capacity_kw=80):
    project_capacity({'capacity_kw':capacity_kw})
    return '80 + 30 kW' if capacity_kw=='both' else str(capacity_kw)+' kW'


def project_suffix(capacity_kw=80):
    project_capacity({'capacity_kw':capacity_kw})
    return {80:'',30:'_30kw','both':'_both'}[capacity_kw]


def project_code(capacity_kw=80):
    project_capacity({'capacity_kw':capacity_kw})
    return '80_30' if capacity_kw=='both' else str(capacity_kw)
