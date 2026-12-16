"""Native and custom Streamlit surfaces share the same presentation adapters."""
import json
import unittest
from streamlit.testing.v1 import AppTest

class MinimalNativeTests(unittest.TestCase):
    def setUp(self):
        import streamlit as st
        import streamlit.components.v1 as components
        self.originals={name:getattr(st,name) for name in ('html','markdown','plotly_chart','dataframe','table')}
        self.components=(components.html,components.declare_component)
        self.installed=getattr(st,'_wind_minimal_theme_installed',None)

    def tearDown(self):
        import streamlit as st
        import streamlit.components.v1 as components
        for name,value in self.originals.items():setattr(st,name,value)
        components.html,components.declare_component=self.components
        if self.installed is None:
            if hasattr(st,'_wind_minimal_theme_installed'):delattr(st,'_wind_minimal_theme_installed')
        else:st._wind_minimal_theme_installed=self.installed
        st.cache_resource.clear()

    def test_tabs_charts_controls_and_iframe_survive_global_theme(self):
        app=AppTest.from_string('''
import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go
from minimal_theme import install_minimal_theme,preserve_chart_colors
install_minimal_theme()
st.session_state.setdefault('capacity','80 kW')
tabs=st.tabs(['Evaluación','Datos y supuestos','Resultados y caja'])
with tabs[0]:
 st.selectbox('Proyecto',['80 kW','30 kW','Ambos'],key='capacity')
 st.plotly_chart(go.Figure(go.Bar(x=['red'],y=[12085.6],marker_color='#008080')),key='chart')
 with preserve_chart_colors():
  st.plotly_chart(go.Figure(go.Bar(x=['Riesgo'],y=[500.],marker_color='#e19b27')),key='preserved-chart')
 st.html('<p style="color:#008080">Costo: US$ 12.085,60</p>')
 components.html('<html><head></head><body>Vista interactiva</body></html>',height=100)
with tabs[1]:st.number_input('Densidad',value=7850.)
with tabs[2]:st.write('Resultado '+st.session_state['capacity'])
''',default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertEqual([t.label for t in app.tabs],['Evaluación','Datos y supuestos','Resultados y caja'])
        chart=json.loads(app.get('plotly_chart')[0].proto.spec)
        self.assertEqual(chart['data'][0]['y'],[12085.6]);self.assertEqual(chart['data'][0]['x'],['red'])
        self.assertEqual(chart['data'][0]['marker']['color'],'#656565')
        preserved=json.loads(app.get('plotly_chart')[1].proto.spec)
        self.assertEqual(preserved['data'][0]['marker']['color'],'#e19b27')
        self.assertEqual(preserved['data'][0]['y'],[500.])
        self.assertTrue(any('data-minimal-theme-runtime' in component.proto.srcdoc for component in app.get('iframe')))
        app.selectbox(key='capacity').set_value('30 kW').run()
        self.assertFalse(app.exception);self.assertEqual(app.session_state['capacity'],'30 kW')
        self.assertEqual(app.number_input[0].value,7850.)
        self.assertTrue(any('Resultado 30 kW' in m.value for m in app.markdown))

if __name__=='__main__':unittest.main()
