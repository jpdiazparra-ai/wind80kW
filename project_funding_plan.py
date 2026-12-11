"""Allocate the applied Monte Carlo horizon reserve across the original base.

Published contingency is excluded unconditionally. The uniform allocation is a
budget distribution, not the simulated (possibly delayed) monthly cash profile.
Amounts stay unrounded; procurement prices, HH, quantities and dates stay intact.
"""
from copy import deepcopy
import math
import numpy as np
import pandas as pd


def is_contingency(value):
    return str(value).strip().casefold()=='contingencia'


def build_funding_plan(data,monte,currency='USD',fx=980.):
    if currency not in ('USD','CLP') or not math.isfinite(fx) or fx<=0:
        raise ValueError('Moneda o tipo de cambio inválido para distribuir la contingencia.')
    weekly=data['weekly'].loc[~data['weekly'].category.map(is_contingency)].copy()
    amounts=weekly.amount.to_numpy(float)
    if not np.isfinite(amounts).all() or (amounts<0).any():
        raise ValueError('La base de contingencia requiere pagos finitos y no negativos.')
    base=float(weekly.amount.sum());rate=0.;capital=base;confidence=None;preset='Sin simulación válida'
    if monte:
        result=monte['result'];factor=1/fx if currency=='CLP' else 1.
        simulated_base=float(result['base'])*factor;capital=float(result['proposed'])*factor
        if not all(math.isfinite(v) for v in [simulated_base,capital]):
            raise ValueError('El capital de la simulación no es finito.')
        if not math.isclose(base,simulated_base,rel_tol=1e-9,abs_tol=.01):
            raise ValueError('La base de la simulación no coincide con los pagos actuales; actualiza la simulación.')
        if base<=0 or capital<base-.01:
            raise ValueError('La simulación no permite distribuir una reserva sobre esta base.')
        rate=max(0.,(capital-base)/base);confidence=result['confidence'];preset=monte.get('preset','Referencia')
    reserve=base*rate
    # Aggregate the very same allocations as the activities/categories. This is
    # the only Contingencia series, regardless of what the URL contains.
    contingency=weekly.groupby('date',as_index=False).amount.sum()
    contingency['amount']*=rate;contingency['category']='Contingencia'
    plan=dict(data)
    plan['weekly']=pd.concat([weekly,contingency],ignore_index=True)
    plan['monthly']=plan['weekly'].assign(date=plan['weekly'].date.dt.to_period('M').dt.to_timestamp()).groupby(['date','category'],as_index=False).amount.sum()
    plan['totals']={str(k):float(v) for k,v in plan['weekly'].groupby('category',sort=False).amount.sum().items()}
    plan['base']=base;plan['total']=base+reserve
    plan['funding']=dict(base=base,reserve=reserve,capital=base+reserve,rate=rate,
        confidence=confidence,preset=preset,valid=bool(monte),currency='USD',source='Monte Carlo · contingencia adicional al presupuesto base')
    # Monetary source fields remain source fields; derived fields are explicit.
    plan['activities']=[]
    for original in data.get('activities',[]):
        if is_contingency(original.get('category')):continue
        activity=dict(original)
        cost=original.get('includedCost')
        activity['contingencyRate']=rate
        activity['contingencyAmount']=None if cost is None else cost*rate
        activity['plannedCost']=None if cost is None else cost*(1+rate)
        plan['activities'].append(activity)
    parameters=deepcopy(data.get('parameters'))
    if parameters:
        parameters['general']=[r for r in parameters.get('general',[]) if 'contingencia' not in str(r.get('label','')).casefold()]
        if monte:parameters['general'].append(dict(label='Contingencia adicional · Monte Carlo',value=rate,kind='percent',unit='',cell='Monte Carlo',note='(Total a solicitar / presupuesto base sin contingencia − 1). Aplicada una vez a cada actividad y categoría, incluida Compras.'))
        parameters['rules']=[r for r in parameters.get('rules',[]) if 'contingen' not in str(r).casefold()]
        parameters['rules'].append('Monte Carlo calcula la contingencia adicional al presupuesto base; se distribuye proporcionalmente sobre las actividades y categorías base. No se usa el porcentaje de la planilla.')
    plan['parameters']=parameters
    return plan
