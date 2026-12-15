"""Five advance transfers over consecutive execution periods; original dates stay intact."""
import math
import numpy as np
import pandas as pd


def build_release_plan(data,transfers=5,lead_months=1,start_date='2026-12-21'):
    from project_execution_schedule import reprogram_execution
    data=reprogram_execution(data,start_date)
    first_release=pd.Timestamp(start_date).normalize()
    if not isinstance(transfers,int) or not 1<=transfers<=24:raise ValueError('Número de transferencias inválido.')
    if not isinstance(lead_months,int) or not 1<=lead_months<=12:raise ValueError('Anticipación mensual inválida.')
    source=data['weekly'].copy()
    source=source[~source.category.str.strip().str.casefold().eq('contingencia')]
    if not np.isfinite(source.amount.to_numpy(float)).all() or source.amount.lt(0).any():raise ValueError('Los pagos deben ser finitos y no negativos.')
    source['date']=pd.to_datetime(source['date'],errors='raise')
    weekly=source.groupby('date').amount.sum().sort_index();weekly=weekly[weekly>0]
    if weekly.empty:return dict(transfers=[],count=0,leadMonths=lead_months,startDate=first_release.strftime('%Y-%m-%d'),base=0.,method='Sin pagos base positivos.')
    dates=list(weekly.index);amounts=weekly.to_numpy(float);n=len(dates);k=min(transfers,n);total=float(amounts.sum())
    release_dates=[]
    for date in dates:
        release=date-pd.DateOffset(months=lead_months)
        while release.weekday()>4:release-=pd.Timedelta(days=1)
        release_dates.append(release)
    # DP: balanced transfer amounts plus a penalty for holding funds far ahead
    # of execution within a tranche. Every nonempty tranche is consecutive.
    days=np.array([(d-dates[0]).days for d in dates],float)
    sums=np.r_[0.,np.cumsum(amounts)];weighted=np.r_[0.,np.cumsum(amounts*days)]
    cost=np.full((k+1,n+1),np.inf);previous=np.full((k+1,n+1),-1,int);cost[0,0]=0.
    for count in range(1,k+1):
        for end in range(count,n+1):
            for start in range(count-1,end):
                if count>1 and release_dates[start]<=first_release:continue
                amount=sums[end]-sums[start]
                holding=weighted[end]-weighted[start]-days[start]*amount
                score=cost[count-1,start]+(amount/total)**2+.15*holding/(total*30.)
                if score<cost[count,end]:cost[count,end]=score;previous[count,end]=start
    while k>1 and not np.isfinite(cost[k,n]):k-=1
    segments=[];end=n
    for count in range(k,0,-1):
        start=int(previous[count,end]);segments.append((start,end));end=start
    segments.reverse();rows=[]
    for number,(start,end) in enumerate(segments,1):
        release=first_release if number==1 else release_dates[start]
        selected=source[source.date.isin(dates[start:end])]
        categories=selected.groupby('category').amount.sum().sort_values(ascending=False)
        rows.append(dict(id=number,releaseDate=release.strftime('%Y-%m-%d'),executionStart=dates[start].strftime('%Y-%m-%d'),
            executionEnd=dates[end-1].strftime('%Y-%m-%d'),dates=[d.strftime('%Y-%m-%d') for d in dates[start:end]],
            base=float(amounts[start:end].sum()),periods=end-start,primaryCategory=str(categories.index[0]),
            share=float(amounts[start:end].sum()/total)))
    return dict(transfers=rows,count=k,requested=transfers,leadMonths=lead_months,startDate=first_release.strftime('%Y-%m-%d'),base=total,
        method='Agrupación de pagos consecutivos mediante optimización de equilibrio de importes y permanencia de caja (penalización 0,15 por mes ponderado). Primer aporte el 21-12-2026, al inicio de la ejecución reprogramada. Los aportes restantes se liberan después de esa fecha y un mes calendario antes del primer pago de cada tramo; sábado o domingo se anticipa al viernes. No se incluyen feriados bancarios. La contingencia vigente se añade una sola vez y no cambia las fechas de ejecución.')


def capital_injections(data,capital):
    """Whole-project cash inflows, reconciled to the requested capital in cents."""
    from decimal import Decimal,ROUND_HALF_UP,ROUND_FLOOR
    if not math.isfinite(capital) or capital<0:raise ValueError('Capital solicitado inválido.')
    plan=build_release_plan(data)
    cents=int((Decimal(str(capital))*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
    if not plan['transfers']:
        if cents:raise ValueError('No hay pagos base para distribuir el capital solicitado.')
        return dict(plan,capital=0.,injections=[])
    weights=[Decimal(str(t['base'])) for t in plan['transfers']];denominator=sum(weights)
    exact=[Decimal(cents)*weight/denominator for weight in weights]
    allocated=[int(v.to_integral_value(rounding=ROUND_FLOOR)) for v in exact]
    order=sorted(range(len(exact)),key=lambda i:(-(exact[i]-allocated[i]),i))
    for i in order[:cents-sum(allocated)]:allocated[i]+=1
    running=0;injections=[]
    for tranche,amount in zip(plan['transfers'],allocated):
        running+=amount
        injections.append(dict(tranche,amount=amount/100,amountCents=amount,cumulative=running/100,share=amount/cents if cents else 0.))
    return dict(plan,capital=cents/100,capitalCents=cents,injections=injections)
