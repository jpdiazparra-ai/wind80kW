"""Validate each method independently and against shared financial invariants."""
import unittest
import numpy as np
import pandas as pd
from capital_risk import CapitalRiskSettings, latin_hypercube, simulate_capital
from capital_risk_methods import (STRESS_CASES, TORNADO_RANGES, deterministic_case,
    stress_cases, tornado_analysis, simulate_sobol)
from tests.test_capital_risk import cash, ZERO


class RiskMethodsTests(unittest.TestCase):
    def test_latin_stratification_and_same_zero_risk_result(self):
        u=latin_hypercube(1000,7)
        for column in u.T:
            np.testing.assert_array_equal(np.sort(np.floor(column*1000)),np.arange(1000))
        np.testing.assert_array_equal(u,latin_hypercube(1000,7))
        result=simulate_capital(cash(),ZERO,samples=1000,sampling='latin')
        np.testing.assert_array_equal(result['totals'],np.full(1000,300.))
        self.assertEqual(result['excluded'],2)
        self.assertAlmostEqual(result['monthly']['Inversión propuesta'].sum(),result['proposed'])

    def test_stress_known_cost_and_calendar_shift(self):
        result=deterministic_case(cash(),25,3,1,10)
        self.assertAlmostEqual(result['proposed'],414.)
        np.testing.assert_allclose(result['monthly']['Inversión propuesta'],[0,0,0,138,0,276])
        self.assertEqual(result['excluded'],2)
        results,table=stress_cases(cash(),STRESS_CASES)
        self.assertEqual(results['Sin riesgos']['proposed'],300.)
        self.assertEqual(len(table),5)
        with self.assertRaises(ValueError):deterministic_case(cash(),delay=1.5)
        duplicate=STRESS_CASES.copy();duplicate.loc[1,'Escenario']='Sin riesgos'
        with self.assertRaises(ValueError):stress_cases(cash(),duplicate)

    def test_tornado_varies_one_factor_at_a_time(self):
        reference,table,paths=tornado_analysis(cash(),TORNADO_RANGES)
        self.assertAlmostEqual(reference['proposed'],342.)
        row=table.set_index('Variable').loc['Sobrecosto · %']
        self.assertAlmostEqual(row['Inversión con mínimo'],318.)
        self.assertAlmostEqual(row['Inversión con máximo'],393.)
        self.assertAlmostEqual(row['Variación individual'],75.)
        self.assertEqual(len(paths),4)
        invalid=TORNADO_RANGES.copy();invalid.loc[0,'Mínimo']=100
        with self.assertRaises(ValueError):tornado_analysis(cash(),invalid)

    def test_sobol_identifies_the_only_uncertain_factor_and_reconciles_plan(self):
        settings=CapitalRiskSettings((0.,10.,20.),(0.,0.,0.),0.,0.,0,0.)
        result=simulate_sobol(cash(),settings,samples=4096)
        indices=result['indices'].set_index('Riesgo')
        self.assertAlmostEqual(indices.loc['Sobrecostos','S1'],1.,delta=.08)
        self.assertAlmostEqual(indices.loc['Sobrecostos','ST'],1.,delta=.08)
        np.testing.assert_allclose(indices.loc[['Imprevistos','Retrasos'],['S1','ST']],0.)
        self.assertAlmostEqual(result['monthly']['Inversión propuesta'].sum(),result['proposed'])
        self.assertEqual(result['evaluations'],5*4096)
        self.assertEqual(result['samples'],2*4096)
        self.assertEqual(result['excluded'],2)
        self.assertTrue(np.isfinite(indices.loc['Sobrecostos','ST inferior 95 %']))

    def test_no_variance_has_undefined_sobol_indices_not_fake_importance(self):
        result=simulate_sobol(cash(),ZERO,samples=512)
        self.assertTrue(result['indices'][['S1','ST']].isna().all().all())


if __name__=='__main__':unittest.main()
