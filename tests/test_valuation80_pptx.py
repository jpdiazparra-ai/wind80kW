"""Financial meaning and native PowerPoint contract for the SUB BLOQUE 5 export."""
from io import BytesIO
import unittest
from copy import deepcopy

import pandas as pd
from pptx import Presentation
from streamlit.testing.v1 import AppTest

from tests.test_valuation80 import model, SCRIPT
from valuation80_pptx import build_valuation80_pptx


def all_text(deck):
    parts=[]
    for slide in deck.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:parts.append(shape.text)
            if shape.has_table:
                parts.extend(cell.text for row in shape.table.rows for cell in row.cells)
    return '\n'.join(parts)


class Valuation80PresentationTests(unittest.TestCase):
    def test_download_is_available_in_subblock_five(self):
        app=AppTest.from_string(SCRIPT,default_timeout=30).run()
        self.assertFalse(app.exception)
        buttons=app.get('download_button')
        export=next(item for item in buttons if item.proto.label=='PPT · 10 láminas')
        self.assertTrue(export.proto.url)
        self.assertFalse(export.proto.disabled)

    def test_ten_editable_slides_and_financial_separation(self):
        m=model(); before=deepcopy(m)
        deck=Presentation(BytesIO(build_valuation80_pptx(m)))
        self.assertEqual(len(deck.slides),10)
        self.assertEqual(deck.core_properties.author,'Vertical Axis Wind Turbine')
        text=all_text(deck)
        self.assertIn('Vertical Axis Wind Turbine',text)
        self.assertNotIn('Ventorq Technologies',text)
        for label in ['Índice','APORTE PRIMARIO','PAGO SECUNDARIO','BRECHA PARA CAJA OBJETIVO',
                      'ACTIVOS APORTADOS EN ESPECIE','Presupuesto base','Sin atender']:
            self.assertIn(label,text)
        self.assertIn('no financia la operación',text)
        self.assertEqual(sum(sh.has_chart for sl in deck.slides for sh in sl.shapes),3)
        for _,r in m['development'].iterrows():self.assertIn(r['Hito y entregable'],text)
        pd.testing.assert_frame_equal(m['annual'],before['annual'])
        self.assertEqual(m['scalars'],before['scalars'])

    def test_currency_conversion_once_and_source_values(self):
        m=model();fx=1000
        usd=Presentation(BytesIO(build_valuation80_pptx(m,'USD',fx)))
        clp=Presentation(BytesIO(build_valuation80_pptx(m,'CLP',fx)))
        for deck,mult,prefix in [(usd,1,'US$ '),(clp,fx,'CLP ')]:
            text=all_text(deck)
            for key in ['primary','secondary','dcf','assets_in_kind','cash_gap']:
                formatted=f'{m["scalars"][key]*mult:,.0f}'.replace(',','.')
                self.assertIn(prefix+formatted,text)
        c1=next(sh.chart for sh in usd.slides[4].shapes if sh.has_chart)
        c2=next(sh.chart for sh in clp.slides[4].shapes if sh.has_chart)
        self.assertAlmostEqual(c1.series[0].values[0],c2.series[0].values[0])
        self.assertAlmostEqual(c1.series[0].values[0],m['evaluation']['projection'].iloc[0]['sales']/1000)

    def test_missing_numbers_remain_unreported(self):
        m=model();m['scalars']['cash_gap']=float('nan')
        self.assertIn('Sin informar',all_text(Presentation(BytesIO(build_valuation80_pptx(m)))))
        for currency,fx in [('EUR',980),('USD',0),('CLP',float('nan'))]:
            with self.assertRaises(ValueError):build_valuation80_pptx(m,currency,fx)


if __name__=='__main__':unittest.main()
