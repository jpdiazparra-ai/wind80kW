"""The horizon reserve is distributed once, including procurement activities."""
from copy import deepcopy
import unittest
import pandas as pd
from project_funding_plan import build_funding_plan
from project_pdf_report import prepare_report
from project_flow_view import project_simulation_cash
from tests.test_project_flow import fixture_flow


def fixture():
    data=fixture_flow()
    for key in ['weekly','monthly']:
        data[key].loc[data[key].category.eq('Ingeniería'),'category']='Compras'
    data['totals']['Compras']=data['totals'].pop('Ingeniería')
    data['activities']=[dict(id='G-01',label='Gestión',category='Gestión',includedCost=100.,cost=100.,hh=8.,quantity=8.,rate=12.5,payments=[dict(date='2026-11-30',amount=50.),dict(date='2026-12-07',amount=50.)]),
                        dict(id='C-01',label='Generador',category='Compras',includedCost=200.,cost=200.,hh=None,quantity=1.,rate=200.,payments=[dict(date='2026-11-30',amount=100.),dict(date='2026-12-07',amount=100.)])]
    data['parameters']={'general':[dict(label='Contingencia de planilla',value=.1,kind='percent',cell='C6')],'rules':['Contingencia fija de origen 10 %']}
    return data


def monte(capital=345.,factor=1.):
    return {'result':dict(base=300.*factor,proposed=capital*factor,reserve=(capital-300.)*factor,confidence=80),'preset':'Referencia'}


class FundingPlanTests(unittest.TestCase):
    def test_ignores_url_contingency_and_applies_one_rate_to_every_activity_including_purchases(self):
        data=fixture();original=deepcopy(data)
        data['weekly'].loc[data['weekly'].category.eq('Contingencia'),'amount']=999999.
        data['monthly']['amount']=999999.
        plan=build_funding_plan(data,monte())
        self.assertAlmostEqual(plan['funding']['rate'],.15)
        self.assertAlmostEqual(plan['weekly'].amount.sum(),345.)
        self.assertAlmostEqual(plan['monthly'].amount.sum(),345.)
        self.assertAlmostEqual(plan['totals']['Contingencia'],45.)
        self.assertAlmostEqual(plan['totals']['Compras'],200.) # chart base + separate reserve
        self.assertAlmostEqual(plan['activities'][1]['plannedCost'],230.)
        self.assertAlmostEqual(plan['activities'][1]['contingencyAmount'],30.)
        self.assertEqual(plan['activities'][1]['quantity'],1.)
        self.assertEqual(plan['activities'][1]['rate'],200.)
        self.assertEqual(data['activities'],original['activities'])
        self.assertEqual(data['parameters'],original['parameters'])
        self.assertAlmostEqual(plan['parameters']['general'][0]['value'],.15)
        self.assertEqual(plan['parameters']['general'][0]['cell'],'Monte Carlo')

    def test_fx_and_reapplication_do_not_compound_or_simulate_the_reserve(self):
        data=fixture();plan=build_funding_plan(data,monte(factor=980.),'CLP',980.)
        updated=build_funding_plan(plan,monte(375.))
        self.assertAlmostEqual(updated['total'],375.)
        self.assertAlmostEqual(updated['funding']['rate'],.25)
        self.assertAlmostEqual(updated['activities'][1]['plannedCost'],250.)
        self.assertAlmostEqual(project_simulation_cash(updated)['Referencia por validar CLP'].sum(),300.)

    def test_period_category_and_toggle_reconcile_with_the_same_allocations(self):
        plan=build_funding_plan(fixture(),monte())
        for include,factor in [(True,1.15),(False,1.)]:
            for category,base in [('Compras',200.),('Gestión',100.),(None,300.)]:
                for period,fraction,cumulative in [(None,1.,False),('2026-11-30',.5,False),('2026-12-07',1.,True)]:
                    model=prepare_report(plan,{'flow':dict(focus=category,period=period,include=include,cumulative=cumulative)})
                    target=base*fraction*factor
                    self.assertAlmostEqual(model['base'],target)
                    self.assertAlmostEqual(model['categories'].sum(),target)
                    self.assertAlmostEqual(sum(a['selectedPayment'] for a in model['activities']),target)
                    self.assertAlmostEqual(model['monthly'].amount.sum(),target)
        all_rows=prepare_report(plan,{})
        self.assertNotIn('Contingencia',all_rows['categories'].index) # distributed, never double-counted

    def test_removed_contingency_and_missing_simulation_never_fall_back_to_ten_percent(self):
        data=fixture()
        for key in ['weekly','monthly']:data[key]=data[key][~data[key].category.eq('Contingencia')]
        data['totals'].pop('Contingencia');data['total']=300.
        self.assertAlmostEqual(build_funding_plan(data,monte())['total'],345.)
        no_simulation=build_funding_plan(data,None)
        self.assertEqual(no_simulation['funding']['rate'],0.)
        self.assertEqual(no_simulation['total'],300.)
        self.assertFalse(no_simulation['funding']['valid'])

    def test_stale_simulation_and_invalid_capital_are_rejected(self):
        stale=monte();stale['result']['base']=301.
        with self.assertRaisesRegex(ValueError,'no coincide'):build_funding_plan(fixture(),stale)
        with self.assertRaisesRegex(ValueError,'finito'):build_funding_plan(fixture(),monte(float('nan')))

if __name__=='__main__':unittest.main()
