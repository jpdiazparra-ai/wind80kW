"""The tab exporter records full source tables and figures without global patches."""
import base64
import json
import re
import unittest
from io import StringIO

import pandas as pd
from streamlit.testing.v1 import AppTest


class ValuationHTMLExportTests(unittest.TestCase):
    def test_scope_captures_every_row_and_applied_figure_only_inside_scope(self):
        app=AppTest.from_string('''
import pandas as pd
import plotly.graph_objects as go
from valuation_html_export import export_scope,export_dataframe,export_plotly_chart
export_dataframe(pd.DataFrame({'Outside':['not captured']}))
with export_scope():
 export_dataframe(pd.DataFrame({'Actividad':['A'+str(i) for i in range(350)],'USD':[i*100 for i in range(350)]}).style.format({'USD':'US$ {:,.0f}'}),hide_index=True,height=100)
 export_plotly_chart(go.Figure(go.Bar(x=['Actual'],y=[12345])),key='inside')
export_dataframe(pd.DataFrame({'Outside':['also not captured']}))
''',default_timeout=30).run()
        self.assertFalse(app.exception)
        markers=[]
        for item in app.get('html'):
            match=re.search(r'data-valuation-export="(.*?)" data-payload="(.*?)"',item.proto.body)
            if match:markers.append((match[1],base64.b64decode(match[2]).decode()))
        self.assertEqual([m[0] for m in markers],['table','chart'])
        frame=pd.read_html(StringIO(markers[0][1]))[0]
        self.assertEqual(len(frame),350)
        self.assertEqual(frame.iloc[-1]['Actividad'],'A349')
        self.assertIn('US$ 34,900',markers[0][1])
        self.assertEqual(json.loads(markers[1][1])['data'][0]['y'],[12345])

    def test_exported_headings_use_display_currency_labels(self):
        app=AppTest.from_string('''
import pandas as pd
import streamlit as st
from valuation_html_export import export_scope,export_dataframe
with export_scope():
 export_dataframe(pd.DataFrame({'Cost USD':[98000]}).style.format('{:,.0f}'),hide_index=True,
    column_config={'Cost USD':st.column_config.NumberColumn('Costo CLP')})
''').run()
        self.assertFalse(app.exception)
        marker=next(i.proto.body for i in app.get('html') if 'data-payload' in i.proto.body)
        table=base64.b64decode(re.search('data-payload="(.*?)"',marker)[1]).decode()
        self.assertIn('Costo CLP',table)
        self.assertIn('98,000',table)


if __name__=='__main__':unittest.main()
