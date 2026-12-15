"""Scenario calendar: move execution to the requested start without changing budgets."""
from copy import deepcopy
import pandas as pd

EXECUTION_START='2026-12-21'


def reprogram_execution(data,start_date=EXECUTION_START):
    target=pd.Timestamp(start_date).normalize()
    if data.get('executionSchedule',{}).get('startDate')==target.strftime('%Y-%m-%d'):return data
    result=deepcopy(data)
    weekly=result['weekly'];positive=weekly[weekly.amount.gt(0)&~weekly.category.str.strip().str.casefold().eq('contingencia')]
    candidates=list(pd.to_datetime(positive.date))
    for a in result.get('activities',[]):
        if a.get('start'):
            value=pd.to_datetime(a['start'],errors='coerce')
            if not pd.isna(value):candidates.append(value)
    if not candidates:return result
    original=min(candidates).normalize();offset=target-original
    def shift(value):
        if not value:return value
        date=pd.to_datetime(value,errors='coerce')
        return value if pd.isna(date) else (date+offset).strftime('%Y-%m-%d')
    result['weekly']['date']=pd.to_datetime(result['weekly'].date)+offset
    result['weekly']=result['weekly'][result['weekly'].date.ge(target)|result['weekly'].amount.ne(0)].reset_index(drop=True)
    result['monthly']=result['weekly'].assign(date=result['weekly'].date.dt.to_period('M').dt.to_timestamp()).groupby(['date','category'],as_index=False).amount.sum()
    for a in result.get('activities',[]):
        for field in ['start','end']:
            if a.get(field):a.setdefault('original'+field.title(),a[field]);a[field]=shift(a[field])
        for payment in a.get('payments',[]):
            payment.setdefault('originalDate',payment['date']);payment['date']=shift(payment['date'])
    by_id={a['id']:a for a in result.get('activities',[])}
    for purchase in result.get('purchases',[]):
        if purchase.get('gantt'):purchase['gantt']=by_id.get(purchase.get('activity'))
    if result.get('parameters'):
        for parameter in result['parameters'].get('general',[]):
            if parameter.get('kind')=='date':
                parameter.setdefault('originalValue',parameter['value']);parameter['value']=shift(parameter['value'])
                parameter['note']=(parameter.get('note','')+' · Fecha reprogramada en este escenario.').strip(' ·')
    result['executionSchedule']=dict(startDate=target.strftime('%Y-%m-%d'),originalStartDate=original.strftime('%Y-%m-%d'),
        offsetDays=int(offset.days),note='Ejecución reprogramada desde el 21-12-2026; Gantt y pagos desplazados juntos, sin modificar importes ni duraciones.')
    return result
