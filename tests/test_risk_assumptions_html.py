"""HTML exports present applied assumptions with readable labels and units."""
import unittest
from html.parser import HTMLParser

class Markup(HTMLParser):
    def __init__(self, html):
        super().__init__();self.tags=[];self.text=[];self.panels=0;self.feed(html)
    def handle_starttag(self,tag,attrs):
        self.tags.append(tag)
        if ('class','assumptions-panel') in attrs:self.panels+=1
    def handle_data(self,data):self.text.append(data)
    def get_text(self,*args,**kwargs):return " ".join(self.text)

from capital_risk import PRESETS
from capital_risk_methods import STRESS_CASES, TORNADO_RANGES
from risk_assumptions_html import assumptions_html, assumptions_collection_html


class AssumptionsTests(unittest.TestCase):
    def test_probabilistic_settings_and_metadata_have_units_and_escape_text(self):
        doc=Markup(assumptions_html('Monte Carlo',dict(settings=PRESETS['Referencia'],samples=5000,confidence=80,seed=42,preset='<script>')))
        text=doc.get_text(' ',strip=True)
        for label in ['Sobrecosto sobre la base','Probabilidad de retraso por partida','8,00 %','2 meses','5.000','P80','<script>']:
            self.assertIn(label,text)
        self.assertEqual(sum(doc.tags.count(t) for t in ('script','pre')),0)
        self.assertEqual(doc.tags.count('table'),3)

    def test_all_four_methods_keep_their_applied_inputs(self):
        configs={
            'Monte Carlo':dict(settings=PRESETS['Referencia'],confidence=90),
            'Pruebas de estrés':dict(cases=STRESS_CASES.to_dict('records'),selected='Problemas simultáneos'),
            'Sensibilidad tornado':dict(ranges=TORNADO_RANGES.to_dict('records'),selected='Sobrecosto · %'),
            'Sensibilidad Sobol':dict(Distribuciones=PRESETS['Referencia'],**{'Muestras base':2048,'Percentil del plan':95}),
        }
        doc=Markup(assumptions_collection_html(configs))
        self.assertEqual(doc.panels,4)
        self.assertEqual(doc.tags.count('style'),1)
        self.assertEqual(doc.tags.count('pre'),0)
        text=doc.get_text(' ',strip=True)
        for label in ['P90','P95','2.048','Escenarios de estrés','Rangos de sensibilidad','Problemas simultáneos','25,00']:
            self.assertIn(label,text)

if __name__=='__main__':unittest.main()
