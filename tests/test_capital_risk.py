"""Financial invariants and explicit sampling assumptions for investment planning."""
import unittest
import numpy as np
import pandas as pd
from capital_risk import CapitalRiskSettings, PRESETS, simulate_capital


def cash():
    return pd.DataFrame({'ID actividad': ['A', 'B', 'C', 'D'],
        '_month': pd.to_datetime(['2027-01-01', '2027-03-01', None, '2027-02-01']),
        'Pendiente validado CLP': [100., 0., 70., None],
        'Referencia por validar CLP': [0., 200., None, None],
        'Saldo pendiente CLP': [100., 200., 70., 900.]})


ZERO = CapitalRiskSettings((0.,0.,0.), (0.,0.,0.), 0.,0.,0,0.)


class CapitalRiskTests(unittest.TestCase):
    def test_zero_risk_reproduces_cash_and_does_not_promote_unscheduled_balances(self):
        result = simulate_capital(cash(), ZERO, samples=1000)
        self.assertEqual(result['included'], 2)
        self.assertEqual(result['excluded'], 2)
        self.assertEqual(result['excluded_balance'], 970)
        self.assertEqual(result['base'], 300)
        self.assertEqual(result['proposed'], 300)
        self.assertEqual(result['reserve'], 0)
        np.testing.assert_array_equal(result['monthly']['Inversión propuesta'], [100.,0.,200.])
        np.testing.assert_array_equal(result['totals'], np.full(1000,300.))
        self.assertEqual(result['path_coverage'], 1)

    def test_shared_fixed_shocks_are_added_once_not_compounded(self):
        settings = CapitalRiskSettings((10.,10.,10.), (5.,5.,5.),100.,0.,0,0.)
        result = simulate_capital(cash(), settings, samples=100)
        np.testing.assert_allclose(result['totals'], 345.)

    def test_delays_shift_cash_extend_horizon_and_charge_only_affected_amounts(self):
        settings = CapitalRiskSettings((0.,0.,0.), (0.,0.,0.),0.,100.,1,2.)
        result = simulate_capital(cash(), settings, samples=100)
        self.assertEqual(result['monthly']['Mes'].iloc[-1],pd.Timestamp('2027-04-01'))
        np.testing.assert_allclose(result['monthly']['Inversión propuesta'], [0.,102.,0.,204.])
        np.testing.assert_allclose(result['totals'],306.)

    def test_seed_reproducibility_reconciliation_and_scale_invariance(self):
        first = simulate_capital(cash(), PRESETS['Tensión'], samples=1000)
        second = simulate_capital(cash(), PRESETS['Tensión'], samples=1000)
        np.testing.assert_array_equal(first['totals'], second['totals'])
        self.assertAlmostEqual(first['monthly']['Inversión propuesta'].sum(), first['proposed'])
        self.assertTrue((first['monthly']['Inversión propuesta'] >= -1e-10).all())
        self.assertAlmostEqual(first['proposed'],np.quantile(first['totals'], .8))
        self.assertLessEqual(first['path_coverage'],first['total_coverage'])
        scaled = cash()
        scaled[['Pendiente validado CLP','Referencia por validar CLP']] *= 980
        converted = simulate_capital(scaled,PRESETS['Tensión'],samples=1000)
        np.testing.assert_allclose(converted['totals'],first['totals']*980)

    def test_invalid_settings_and_negative_cash_fail_explicitly(self):
        for settings in [CapitalRiskSettings(overrun=(10.,5.,20.)),CapitalRiskSettings(delay_probability=101.),CapitalRiskSettings(max_delay=1.5)]:
            with self.assertRaises(ValueError):simulate_capital(cash(),settings,samples=100)
        negative=cash();negative.loc[0,'Pendiente validado CLP']=-100
        with self.assertRaisesRegex(ValueError,'negativos'):simulate_capital(negative,ZERO,samples=100)
        with self.assertRaises(ValueError):simulate_capital(cash().iloc[2:],samples=100)


if __name__ == '__main__':unittest.main()
