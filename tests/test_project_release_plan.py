"""Advance transfers conserve capital and cover every scheduled payment in time."""
from copy import deepcopy
import unittest
import pandas as pd
from project_release_plan import build_release_plan
from project_execution_schedule import reprogram_execution
from project_pdf_report import prepare_report
from tests.test_project_capacity import actual30


class ReleasePlanTests(unittest.TestCase):
    def test_exactly_five_transfers_from_december21_and_no_cash_shortfall(self):
        data=reprogram_execution(actual30());before=data['weekly'].copy(deep=True);plan=build_release_plan(data)
        self.assertEqual(plan['count'],5)
        self.assertEqual(len({t['releaseDate'] for t in plan['transfers']}),5)
        base=data['weekly'][~data['weekly'].category.str.casefold().eq('contingencia')].groupby('date').amount.sum()
        self.assertAlmostEqual(sum(t['base'] for t in plan['transfers']),base.sum())
        self.assertEqual(sum(t['periods'] for t in plan['transfers']),int((base>0).sum()))
        dates=[d for t in plan['transfers'] for d in t['dates']]
        self.assertEqual(len(dates),len(set(dates)))
        events={}
        for t in plan['transfers']:
            release=pd.Timestamp(t['releaseDate']);need=pd.Timestamp(t['executionStart'])
            if t['id']==1:self.assertEqual(release,pd.Timestamp('2026-12-21'));self.assertLessEqual(release,need)
            else:self.assertGreater(release,pd.Timestamp('2026-12-21'));self.assertLessEqual(release,need-pd.DateOffset(months=1))
            self.assertLess(release.weekday(),5)
            events[release]=events.get(release,0)+t['base']
        for when,amount in base.items():events[when]=events.get(when,0)-amount
        cash=0
        for date,amount in sorted(events.items()):cash+=amount;self.assertGreaterEqual(cash,-.00001,str(date))
        self.assertAlmostEqual(cash,0.)
        pd.testing.assert_frame_equal(data['weekly'],before)

    def test_january_execution_is_released_in_december_and_short_horizon_is_explicit(self):
        data=dict(weekly=pd.DataFrame({'date':pd.to_datetime(['2027-01-04','2027-01-11']),
            'category':['Compras','Compras'],'amount':[100000.,5000.]}))
        plan=build_release_plan(data)
        self.assertEqual(plan['requested'],5);self.assertEqual(plan['count'],1)
        self.assertEqual(plan['transfers'][0]['releaseDate'][:7],'2026-12')
        self.assertEqual(plan['transfers'][0]['base'],105000.)

    def test_report_release_filter_selects_original_execution_dates(self):
        data=reprogram_execution(actual30());plan=build_release_plan(data);t=plan['transfers'][2]
        report=prepare_report(data,{'flow':dict(release=True,period=t['releaseDate'],mode='weekly',include=False)})
        self.assertAlmostEqual(report['weekly'].amount.sum(),t['base'])
        self.assertIn('Liberación anticipada',report['scope'])
        self.assertTrue(set(report['weekly'].date.dt.strftime('%Y-%m-%d')).issubset(set(t['dates'])))

    def test_injections_sum_to_exact_requested_capital_in_cents(self):
        from project_release_plan import capital_injections
        result=capital_injections(actual30(),707774.05)
        self.assertEqual(result['count'],5)
        self.assertEqual(sum(t['amountCents'] for t in result['injections']),70777405)
        self.assertEqual(result['injections'][-1]['cumulative'],707774.05)
        self.assertEqual(result['capital'],707774.05)

    def test_execution_reprograms_gantt_and_payments_together_without_changing_costs(self):
        original=actual30();data=reprogram_execution(original)
        self.assertEqual(data['executionSchedule']['startDate'],'2026-12-21')
        self.assertAlmostEqual(data['weekly'].amount.sum(),original['weekly'].amount.sum())
        starts=[pd.Timestamp(a['start']) for a in data['activities'] if a.get('start')]
        self.assertEqual(min(starts),pd.Timestamp('2026-12-21'))
        offset=pd.Timedelta(days=data['executionSchedule']['offsetDays'])
        for a,b in zip(original['activities'],data['activities']):
            self.assertEqual(a['includedCost'],b['includedCost'])
            if a.get('start'):self.assertEqual(pd.Timestamp(b['start'])-pd.Timestamp(a['start']),offset)
            for first,last in zip(a['payments'],b['payments']):
                self.assertEqual(first['amount'],last['amount'])
                self.assertEqual(pd.Timestamp(last['date'])-pd.Timestamp(first['date']),offset)
        self.assertEqual(reprogram_execution(data)['executionSchedule'],data['executionSchedule'])

    def test_zero_or_invalid_payments_do_not_generate_fictional_transfers(self):
        data=actual30();data['weekly']['amount']=0.
        self.assertEqual(build_release_plan(data)['count'],0)
        data['weekly'].loc[0,'amount']=-1.
        with self.assertRaises(ValueError):build_release_plan(data)
