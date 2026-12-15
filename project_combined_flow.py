"""Consolidate published projects by calendar date, retaining each source identity."""
from copy import deepcopy
import re
import pandas as pd
from project_sources import project_capacity,project_label


def combine_project_flows(projects):
    if sorted(project_capacity(d) for d in projects)!=[30,80]:
        raise ValueError('La vista Ambos requiere los proyectos de 80 kW y 30 kW.')
    result=dict(capacity_kw='both',activities=[],purchases=[],issues=[],detail_issues=[],purchase_issues=[],sources=[])
    parameters={k:[] for k in ['general','materials','tariffs','technical','rules','categories','statuses']}
    weekly=[];monthly=[];totals={};base=0.;total=0.;fetched=[]
    for data in projects:
        capacity=project_capacity(data);label=project_label(capacity);prefix=str(capacity)+'-'
        result['sources'].append(dict(capacity_kw=capacity,url=data.get('url',''),source=data.get('source',''),fetched=data.get('fetched','')))
        fetched.append(label+': '+data.get('fetched','Sin fecha'))
        for field in ['issues','detail_issues','purchase_issues']:
            result[field].extend(label+' · '+message for message in data.get(field,[]))
        weekly.append(data['weekly'].copy());monthly.append(data['monthly'].copy())
        base+=data['base'];total+=data['total']
        for name,value in data['totals'].items():totals[name]=totals.get(name,0.)+value
        activity_map={a['id']:prefix+a['id'] for a in data.get('activities',[])}
        def predecessors(text):
            if not activity_map:return text
            pattern=r'(?<![\w-])('+ '|'.join(re.escape(k) for k in sorted(activity_map,key=len,reverse=True))+r')(?![\w-])'
            return re.sub(pattern,lambda m:activity_map[m[0]],text)
        by_id={}
        for original in data.get('activities',[]):
            activity=deepcopy(original)
            activity.update(id=activity_map[original['id']],originalId=original['id'],project=label,
                label=label+' · '+original.get('label',''),predecessors=predecessors(original.get('predecessors') or ''))
            result['activities'].append(activity);by_id[activity['id']]=activity
        for original in data.get('purchases',[]):
            purchase=deepcopy(original);activity_id=activity_map.get(original.get('activity'))
            purchase.update(id=prefix+original['id'],originalId=original['id'],project=label,
                label=label+' · '+original.get('label',''),activity=activity_id or original.get('activity',''),gantt=by_id.get(activity_id))
            result['purchases'].append(purchase)
        source_parameters=data.get('parameters') or {}
        for key,label_key in [('general','label'),('materials','material'),('tariffs','label'),('technical','title')]:
            for original in source_parameters.get(key,[]):
                entry=deepcopy(original);entry[label_key]=label+' · '+str(entry.get(label_key,''))
                if 'cell' in entry:entry['cell']=label+' · '+entry['cell']
                parameters[key].append(entry)
        parameters['rules'].extend(label+' · '+r for r in source_parameters.get('rules',[]))
        for key in ['categories','statuses']:
            parameters[key]=list(dict.fromkeys(parameters[key]+source_parameters.get(key,[])))
    def aggregate(frames):
        return pd.concat(frames,ignore_index=True).groupby(['date','category'],as_index=False,sort=True).amount.sum()
    result.update(weekly=aggregate(weekly),monthly=aggregate(monthly),totals=totals,base=base,total=total,
        parameters=parameters if any(parameters.values()) else None,fetched=' · '.join(fetched),url='',source='')
    return result
