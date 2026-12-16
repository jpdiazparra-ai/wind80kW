"""Commercial reference prices stay independent of execution costs and cash."""
from pathlib import Path
import unittest
from project_flow_source import parse_published_flow, read_sheets, parse_gantt_components
from project_flow_view import flow_payload
from tests.test_project_capacity import actual30

FIXTURE=Path(__file__).parent/'fixtures/project30_commercial_published.xlsx'

class CommercialCostTests(unittest.TestCase):
    def test_published_commercial_values_match_category_components_and_preserve_shifted_fields(self):
        data=parse_published_flow(FIXTURE.read_bytes()); rows=data['activities']; cells=read_sheets(FIXTURE.read_bytes())['Gantt']
        known=[a for a in rows if a['commercialCost'] is not None]
        self.assertAlmostEqual(sum(a['commercialCost'] for a in known),66150.6696)
        self.assertEqual(len(known),27)
        moldes=[a for a in rows if a['category']=='Moldes y FRP']
        self.assertEqual(len(moldes),4)
        self.assertAlmostEqual(sum(a['commercialCost'] for a in moldes),12085.6)
        for a in rows:
            r=a['commercialCostCell'].split('!S')[1]
            for name,col in [('commercialCost','S'),('package','T'),('source','U'),('status','V'),('notes','W'),('supplier','X')]:
                self.assertEqual(a[name],cells[col+r] if name=='commercialCost' else str(cells.get(col+r) or '').strip())
        self.assertEqual(data['detail_issues'],[])
        data['capacity_kw']=30
        payload=flow_payload(data)
        self.assertEqual(payload['activities'][0]['commercialCost'],4571.2)
        self.assertAlmostEqual(data['base'],154188.587)

    def test_zero_is_known_and_missing_remains_missing_without_budget_or_payment_changes(self):
        sheets=read_sheets(FIXTURE.read_bytes());before,_=parse_gantt_components(sheets)
        sheets['Gantt']['S7']=None; sheets['Gantt']['S8']=0.
        after,_=parse_gantt_components(sheets)
        self.assertIsNone(after[0]['commercialCost']);self.assertEqual(after[1]['commercialCost'],0.)
        for old,new in zip(before,after):
            self.assertEqual(old['includedCost'],new['includedCost']);self.assertEqual(old['payments'],new['payments'])
        self.assertTrue(all(a['commercialCost'] is None for a in actual30()['activities']))

if __name__=='__main__':unittest.main()
