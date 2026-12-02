"""Consolidated exports keep one current scope and distinguish unlike analyses."""
import unittest
import re
import numpy as np
from capital_risk import CapitalRiskSettings
from capital_risk_methods import FACTORS, TORNADO_RANGES
from capital_risk_summary import resolved_inputs, run_all, build_general_report
from tests.test_capital_risk import cash


class GeneralReportTests(unittest.TestCase):
    def test_defaults_are_explicit_and_all_results_reconcile_to_the_same_base(self):
        configs=resolved_inputs({})
        configs['Monte Carlo']['samples']=1000
        configs['Sensibilidad Sobol']['samples']=512
        bundle=run_all(cash(),configs)
        self.assertEqual(len(bundle['results']),4)
        for method,result in bundle['results'].items():
            self.assertEqual(result['base'],300.)
            self.assertEqual(result['excluded'],2)
            self.assertAlmostEqual(result['monthly']['Inversión propuesta'].sum(),result['proposed'])
            self.assertAlmostEqual(bundle['monthly'][method].sum(),result['proposed'])
        maps=bundle['maps']
        self.assertAlmostEqual(maps['totals'][-1,-1],300*(1+(25+5+3*1)/100))
        np.testing.assert_allclose(maps['monthly'].loc[FACTORS[0]].sum(),300*.25)
        html=build_general_report(bundle,'80 kW','USD')
        for section in ['monte-carlo','estres','tornado','sobol','mapas']:
            self.assertIn('id="'+section+'"',html)
        self.assertIn('US$ 300,00',html)
        self.assertIn('Valores iniciales',html)
        self.assertNotIn('Hipercubo',html)
        self.assertFalse(bool(re.search(r'<script[^>]+src=',html)), 'El informe debe incluir sus scripts sin conexión.')

    def test_last_applied_settings_are_used_and_new_scope_is_recomputed(self):
        custom=CapitalRiskSettings((50.,50.,50.),(0.,0.,0.),0.,0.,0,0.)
        ranges=TORNADO_RANGES.copy();ranges.loc[0,'Máximo']=60.
        configs=resolved_inputs({'Monte Carlo':dict(settings=custom,preset='Tensión',samples=1000,confidence=95),
            'Sensibilidad tornado':dict(ranges=ranges,selected=FACTORS[0])})
        configs['Sensibilidad Sobol']['samples']=512
        selected=cash().iloc[:1]
        bundle=run_all(selected,configs)
        self.assertEqual(bundle['results']['Monte Carlo']['proposed'],150.)
        self.assertTrue((bundle['comparison']['Base calendarizada']==100.).all())
        self.assertAlmostEqual(bundle['maps']['totals'][-1,-1],168.)
        self.assertEqual(configs['Monte Carlo']['origin'],'Últimos supuestos aplicados')
        self.assertTrue(configs['Pruebas de estrés']['origin'].startswith('Valores iniciales'))


if __name__=='__main__':unittest.main()
