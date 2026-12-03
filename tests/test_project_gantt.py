import json
import re
import unittest
from project_gantt_view import gantt_activities,build_gantt_html
from project_procurement import procurement_summary

class ScheduleAndProcurementTests(unittest.TestCase):
    def test_dates_and_milestones_are_source_driven_and_filters_are_independent(self):
        data={'activities':[dict(id='G-01',label='Gestión',category='Gestión',owner='Equipo',start='2026-11-30',end='2027-12-31',duration=57),dict(id='I-01',label='Hito ingeniería',category='Ingeniería',owner='Jefe',start='2027-02-01',end='2027-02-01',duration=0),dict(id='I-02',label='Sin fechas',category='Ingeniería',owner='Jefe',start=None,end=None,duration=2)]}
        rows=gantt_activities(data);self.assertTrue(rows[0]['dated']);self.assertEqual(rows[0]['end'],'2027-12-31');self.assertTrue(rows[1]['milestone']);self.assertFalse(rows[2]['dated'])
        filtered=gantt_activities(data,{'category':'Ingeniería','owner':'Jefe','search':'hito'})
        self.assertEqual([r['id'] for r in filtered],['I-01'])
        self.assertNotIn('dated',data['activities'][0])
        html=build_gantt_html(data,'channel');payload=json.loads(re.search(r'<script id="gantt-data" type="application/json">(.*?)</script>',html,re.S)[1])
        self.assertEqual(payload['reportChannel'],'channel');self.assertEqual(len(payload['activities']),3)
        self.assertTrue('section:\'gantt\'' in html)
    def test_origins_counts_costs_suppliers_and_missing_lead_reconcile(self):
        rows=[dict(id='D-01',origin='Importado',supplier='A',total=100.,leadWeeks=4.,quantity=999),dict(id='D-02',origin='Chile',supplier='A',total=200.,leadWeeks=None),dict(id='D-03',origin='Nacional',supplier='B (por confirmar)',total=50.,leadWeeks=0.),dict(id='D-04',origin='Servicio de importación',supplier='',total=25.,leadWeeks=None),dict(id='D-05',origin='',supplier='A',total=None,leadWeeks=2.)]
        s=procurement_summary(rows)
        self.assertEqual(s['count'],5);self.assertEqual(s['imported']['count'],1);self.assertEqual(s['national']['count'],2);self.assertEqual(s['otherCount'],2)
        self.assertEqual(s['national']['amount'],250.);self.assertEqual(s['total'],375.);self.assertEqual(sum(r['count'] for r in s['origins']),5)
        self.assertEqual(sum(r['amount'] for r in s['suppliers']),375.);self.assertEqual(s['pendingCount'],2);self.assertEqual(s['knownLead'],3);self.assertEqual(s['missingCost'],1)
        self.assertEqual(procurement_summary([])['maxLead'],None)

if __name__=='__main__':unittest.main()
