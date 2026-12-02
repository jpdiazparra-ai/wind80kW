"""Preserve published amounts, exclusions and safe text in the interactive calendar."""
import json
import re
import unittest

import pandas as pd

from calendar_html import build_calendar_html, calendar_payload


class CalendarHTMLTests(unittest.TestCase):
    def test_layers_are_preserved_once_per_record_and_blank_layers_remain_visible(self):
        monthly = pd.DataFrame({'_month':pd.to_datetime(['2027-03-01']),
            'Pendiente validado CLP':[0.], 'Referencia por validar CLP':[100.]})
        cash = pd.DataFrame({'ID actividad':['A1','A2','A3'],
            '_month':pd.to_datetime(['2027-03-01']*3),
            'Pendiente validado CLP':[0.,None,None],
            'Referencia por validar CLP':[40.,60.,None],
            'Capas del Archivo':[' Rotor: palas ','',None]})
        payload=calendar_payload(monthly,cash=cash)
        self.assertEqual([row['layer'] for row in payload['rows']],
                         ['Rotor: palas','Sin capa asignada','Sin capa asignada'])
        self.assertEqual([row['id'] for row in payload['rows']],['A1','A2','A3'])
        self.assertTrue(payload['rows'][2]['excluded'])
        self.assertEqual(sum(row['pending'] or 0 for row in payload['rows']),100.)

    def test_missing_schedule_does_not_promote_pending_balance_to_cash(self):
        monthly = pd.DataFrame({'_month': pd.to_datetime(['2027-01-01', '2027-02-01']),
            'Pendiente validado CLP': [0., -20.], 'Referencia por validar CLP': [100., None]})
        cash = pd.DataFrame([
            {'ID actividad': 'A700', 'Concepto / cuota': 'Molde', '_month': pd.Timestamp('2027-01-01'),
             '_date': pd.Timestamp('2027-01-01'), 'Pendiente validado CLP': None,
             'Referencia por validar CLP': None, 'Saldo pendiente CLP': 50000000., 'Alerta caja': 'ID duplicado'},
            {'ID actividad': 'A701', '_month': pd.NaT, 'Pendiente validado CLP': 30.,
             'Referencia por validar CLP': None},
            {'ID actividad': 'A702', '_month': pd.Timestamp('2027-01-01'),
             'Pendiente validado CLP': 0., 'Referencia por validar CLP': None},
        ])
        result = calendar_payload(monthly, cash=cash, currency='USD')
        self.assertEqual(result['months'][0], {'month': '2027-01', 'valid': 0., 'pending': 100.})
        self.assertEqual(result['months'][1]['valid'], -20.)
        self.assertIsNone(result['months'][1]['pending'])
        excluded, no_date, zero = result['rows']
        self.assertTrue(excluded['excluded'])
        self.assertEqual(excluded['reason'], 'Sin importe calendarizado')
        self.assertEqual(excluded['balance'], 50000000.)
        self.assertIsNone(excluded['pending'])
        self.assertEqual(no_date['reason'], 'Sin fecha válida')
        self.assertFalse(zero['excluded'])
        self.assertEqual(result['currency'], 'USD')

    def test_source_text_cannot_terminate_the_embedded_json(self):
        monthly = pd.DataFrame(columns=['_month','Pendiente validado CLP','Referencia por validar CLP'])
        payload = calendar_payload(monthly, criteria=['</script><img src=x onerror=alert(1)>'])
        html = build_calendar_html(payload)
        data = re.search(r'<script type="application/json" id="calendar-data">(.*?)</script>', html, re.S).group(1)
        self.assertNotIn('<img', data)
        self.assertEqual(json.loads(data), payload)
        self.assertNotIn('__CALENDAR_DATA__', html)


if __name__ == '__main__':
    unittest.main()
