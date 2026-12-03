"""Procurement aggregation keeps published origin and supplier references separate."""
import math
import re
from collections import defaultdict


def procurement_summary(rows):
    def finite(v):return isinstance(v,(int,float)) and math.isfinite(v)
    def pending(name):return not name or bool(re.search(r'por definir|a confirmar|por confirmar|\(definir\)',name,re.I))
    origins=defaultdict(list);suppliers=defaultdict(list);labels={}
    for r in rows:
        origin=str(r.get('origin') or 'Sin origen').strip();origins[origin].append(r)
        name=str(r.get('supplier') or 'Por definir').strip();key=name.casefold();labels.setdefault(key,name);suppliers[key].append(r)
    def group(label,items):
        leads=[r['leadWeeks'] for r in items if finite(r.get('leadWeeks')) and r['leadWeeks']>=0]
        known=[r['total'] for r in items if finite(r.get('total'))]
        return dict(label=label,count=len(items),amount=sum(known),knownCost=len(known),maxLead=max(leads) if leads else None,knownLead=len(leads))
    origin_rows=[group(k,v) for k,v in origins.items()];origin_rows.sort(key=lambda r:r['amount'],reverse=True)
    supplier_rows=[{**group(labels[k],v),'pending':pending(labels[k])} for k,v in suppliers.items()];supplier_rows.sort(key=lambda r:r['amount'],reverse=True)
    total=sum(r['total'] for r in rows if finite(r.get('total')))
    imported=[r for r in rows if str(r.get('origin','')).strip().casefold()=='importado'];national=[r for r in rows if str(r.get('origin','')).strip().casefold() in ('nacional','chile')]
    known_lead=[r for r in rows if finite(r.get('leadWeeks')) and r['leadWeeks']>=0]
    return dict(count=len(rows),total=total,origins=origin_rows,suppliers=supplier_rows,imported=group('Importado',imported),national=group('Nacional',national),
        otherCount=len(rows)-len(imported)-len(national),pendingCount=sum(pending(str(r.get('supplier') or '').strip()) for r in rows),
        supplierCount=len(supplier_rows),knownLead=len(known_lead),maxLead=max((r['leadWeeks'] for r in known_lead),default=None),
        missingCost=sum(not finite(r.get('total')) for r in rows),topThreeShare=sum(r['amount'] for r in supplier_rows[:3])/total if total else 0)
