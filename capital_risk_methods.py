"""Stress cases, OAT sensitivity, and grouped variance sensitivity for cash needs."""
import numpy as np
import pandas as pd

from capital_risk import (CapitalRiskSettings, cash_risk_base, summarize_paths,
    uniform_cash_paths)

FACTORS = ['Sobrecosto · %', 'Retraso · meses', 'Costo por mes de retraso · %', 'Imprevisto · %']
STRESS_CASES = pd.DataFrame([
    ['Sin riesgos', 0., 0, 0., 0.],
    ['Sobrecostos', 25., 0, 0., 0.],
    ['Retraso de proveedores', 0., 3, 1., 0.],
    ['Imprevisto puntual', 0., 0, 0., 10.],
    ['Problemas simultáneos', 25., 3, 1., 10.],
], columns=['Escenario', *FACTORS])
TORNADO_RANGES = pd.DataFrame({'Variable': FACTORS,
    'Mínimo': [0., 0., 0., 0.], 'Referencia': [8., 1., 1., 5.], 'Máximo': [25., 3., 3., 15.]})


def prepared_base(cash):
    base, excluded = cash_risk_base(cash)
    if base.empty:
        raise ValueError('No hay partidas con fecha e importe calendarizado para simular.')
    if (base['_amount'] < 0).any():
        raise ValueError('Hay importes calendarizados negativos. Revisa los ajustes antes de simular.')
    if base['_amount'].sum() <= 0:
        raise ValueError('La caja calendarizada debe ser mayor que cero.')
    if len(base) > 5000:
        raise ValueError('La selección supera las 5.000 partidas admitidas.')
    return base, excluded


def deterministic_case(cash, overrun=0., delay=0, delay_cost=0., incident=0.):
    params = np.asarray([overrun, delay, delay_cost, incident], dtype=float)
    if not np.isfinite(params).all() or (params < 0).any():
        raise ValueError('Los supuestos deben ser números finitos y no negativos.')
    if delay != int(delay) or delay > 12 or delay_cost > 50 or max(overrun, incident) > 200:
        raise ValueError('Retraso: entero de 0–12 meses; costo mensual: 0–50 %; sobrecosto e imprevisto: 0–200 %.')
    base, excluded = prepared_base(cash)
    grouped = base.groupby('_month')['_amount'].sum()
    months = pd.date_range(grouped.index.min(), grouped.index.max()+pd.DateOffset(months=int(delay)), freq='MS')
    baseline = grouped.reindex(months, fill_value=0.).to_numpy()
    investment = np.zeros(len(months))
    locations = months.get_indexer(grouped.index) + int(delay)
    investment[locations] = grouped.to_numpy() * (1+(overrun+incident+delay*delay_cost)/100)
    return dict(monthly=pd.DataFrame({'Mes': months, 'Base calendarizada': baseline,
        'Inversión propuesta': investment, 'Inversión acumulada': investment.cumsum()}),
        base=float(baseline.sum()), proposed=float(investment.sum()),
        reserve=float(investment.sum()-baseline.sum()), peak=float(investment.max()),
        included=len(base), excluded=len(excluded),
        excluded_balance=float(pd.to_numeric(excluded.get('Saldo pendiente CLP', pd.Series(dtype=float)), errors='coerce').sum(min_count=1)))


def stress_cases(cash, cases):
    if not len(cases) or len(cases) > 20:
        raise ValueError('Define entre 1 y 20 escenarios.')
    names = cases['Escenario'].fillna('').astype(str).str.strip()
    if names.eq('').any() or names.duplicated().any():
        raise ValueError('Cada escenario debe tener un nombre distinto y no vacío.')
    results, rows = {}, []
    for index, name in zip(cases.index, names):
        values = [float(cases.loc[index, factor]) for factor in FACTORS]
        result = deterministic_case(cash, *values)
        results[name] = result
        rows.append({'Escenario': name, 'Base': result['base'], 'Inversión total': result['proposed'],
            'Reserva': result['reserve'], 'Pico mensual': result['peak']})
    return results, pd.DataFrame(rows)


def tornado_analysis(cash, ranges):
    if ranges['Variable'].tolist() != FACTORS:
        raise ValueError('Deben conservarse las cuatro variables de sensibilidad.')
    values = ranges[['Mínimo', 'Referencia', 'Máximo']].to_numpy(float)
    if not np.isfinite(values).all() or (values[:,0] > values[:,1]).any() or (values[:,1] > values[:,2]).any():
        raise ValueError('Usa mínimo ≤ referencia ≤ máximo en cada variable.')
    center = values[:,1].copy()
    reference = deterministic_case(cash, *center)
    rows, paths = [], {}
    for i, name in enumerate(FACTORS):
        low, high = center.copy(), center.copy()
        low[i], high[i] = values[i,0], values[i,2]
        lower, upper = deterministic_case(cash,*low), deterministic_case(cash,*high)
        paths[name] = (lower, upper)
        rows.append({'Variable': name, 'Inversión con mínimo': lower['proposed'],
            'Inversión de referencia': reference['proposed'], 'Inversión con máximo': upper['proposed'],
            'Variación individual': upper['proposed']-lower['proposed']})
    return reference, pd.DataFrame(rows).sort_values('Variación individual',ascending=False).reset_index(drop=True), paths


def sobol_indices(a, b, hybrids, seed=20261202, resamples=200):
    """Centered Saltelli S1 and Jansen ST estimators, with paired bootstrap CIs.

    See SALib's primary implementation of Saltelli et al. (2010):
    https://salib.readthedocs.io/en/latest/_modules/SALib/analyze/sobol.html
    """
    center = np.mean(np.r_[a,b]); a, b = a-center, b-center
    hybrids = [value-center for value in hybrids]
    variance = np.var(np.r_[a,b])
    names = ['Sobrecostos','Imprevistos','Retrasos']
    if variance <= np.finfo(float).eps * max(1.,np.max(np.abs(np.r_[a,b]))**2):
        return pd.DataFrame([{'Riesgo': name, 'S1': np.nan, 'ST': np.nan,
            'S1 inferior 95 %': np.nan, 'S1 superior 95 %': np.nan,
            'ST inferior 95 %': np.nan, 'ST superior 95 %': np.nan} for name in names])
    rng=np.random.default_rng(seed); indexes=rng.integers(len(a),size=(resamples,len(a)))
    av, bv = a[indexes], b[indexes]
    boot_variance=np.var(np.concatenate([av,bv],axis=1),axis=1)
    safe=np.where(boot_variance > 0,boot_variance,np.nan)
    rows=[]
    for name, hybrid in zip(names,hybrids):
        s1=np.mean(b*(hybrid-a))/variance
        st=.5*np.mean((a-hybrid)**2)/variance
        hv=hybrid[indexes]
        s1_ci=np.nanquantile(np.mean(bv*(hv-av),axis=1)/safe,[.025,.975])
        st_ci=np.nanquantile(.5*np.mean((av-hv)**2,axis=1)/safe,[.025,.975])
        rows.append({'Riesgo':name,'S1':float(s1),'ST':float(st),
            'S1 inferior 95 %':s1_ci[0],'S1 superior 95 %':s1_ci[1],
            'ST inferior 95 %':st_ci[0],'ST superior 95 %':st_ci[1]})
    return pd.DataFrame(rows).sort_values('ST',ascending=False).reset_index(drop=True)


def simulate_sobol(cash, settings=CapitalRiskSettings(), samples=2048, confidence=80, seed=20261202):
    settings.validate()
    if samples not in [512,1024,2048,4096]:
        raise ValueError('Usa 512, 1.024, 2.048 o 4.096 muestras base.')
    if not 50 <= confidence <= 99:
        raise ValueError('El percentil debe estar entre 50 y 99.')
    base, excluded = prepared_base(cash)
    amounts=base['_amount'].to_numpy(float)
    start,last=base['_month'].min(),base['_month'].max()
    months=pd.date_range(start,last+pd.DateOffset(months=settings.max_delay),freq='MS')
    offsets=((base['_month'].dt.year-start.year)*12+base['_month'].dt.month-start.month).to_numpy(int)
    rng=np.random.default_rng(seed)
    a=rng.random((samples,len(amounts)+3)); b=rng.random(a.shape)
    evaluate=lambda u: uniform_cash_paths(amounts,offsets,len(months),settings,u)
    pa,pb=evaluate(a),evaluate(b)
    hybrids=[]
    for group in [slice(0,1),slice(1,3),slice(3,None)]:
        hybrid=a.copy(); hybrid[:,group]=b[:,group]
        hybrids.append(evaluate(hybrid).sum(axis=1))
    indices=sobol_indices(pa.sum(axis=1),pb.sum(axis=1),hybrids,seed)
    result=summarize_paths(np.concatenate([pa,pb]),base,excluded,offsets,months,settings,confidence,seed,'sobol')
    result.update(indices=indices,base_samples=samples,evaluations=samples*5)
    return result
