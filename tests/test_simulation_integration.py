"""Exercise version switching and complete simulator assembly without the network."""
import json
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

SCRIPT = '''
import streamlit as st
from analysis_option import render_analysis_option
st.session_state['option4_view'] = 'valuation80'
with __import__('unittest.mock', fromlist=['patch']).patch(
    'analysis_option.render_valuation80',
    side_effect=lambda nonce, **kwargs: st.write('CURRENT_VERSION_OK'),
):
    render_analysis_option(0, lambda *args, **kwargs: None)
st.write('HOST_CONTINUES')
'''


class SimulationIntegrationTests(unittest.TestCase):
    def test_six_steps_controls_and_return_to_current_version(self):
        with patch('urllib.request.urlopen', side_effect=OSError('offline test')):
            app = AppTest.from_string(SCRIPT, default_timeout=40).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.header[0].value, 'Caso de Inversión · 80 kW')
            self.assertEqual(app.radio(key='subblock5_version').value,
                             'Versión 1 · Caso de inversión actual')
            self.assertIn('CURRENT_VERSION_OK', [item.value for item in app.markdown])
            self.assertFalse(app.get('component_instance'))

            app.radio(key='subblock5_version').set_value('Versión 2 · Simulación completa').run()
            self.assertFalse(app.exception)
            self.assertEqual(app.radio(key='aerodynamic_source').value, 'QBlade · V80 (HTML)')
            html = json.loads(app.get('component_instance')[0].proto.json_args)['html']
            for step in range(1, 7):
                self.assertIn(f'id="step-{step}"', html)
            for placeholder in ('__PAYLOAD__', '__IFC_DATA__', '__COST_DATA__',
                                '__MODEL_JS__', '__DASHBOARD_JS__', '__THREE_JS__',
                                '__ENERGY_FLOW_HTML__', '__ENERGY_FLOW_CSS__', '__ENERGY_FLOW_JS__'):
                self.assertNotIn(placeholder, html)
            first_step = html.split('id="step-1"', 1)[1].split('id="step-2"', 1)[0]
            for control in ('ef-ifc', 'ef-time', 'ef-load', 'ef-capacity', 'ef-play'):
                self.assertIn(f'id="{control}"', first_step)
            self.assertIn('EnergyFlow.init()', html)
            self.assertIn('HOST_CONTINUES', [item.value for item in app.markdown])

            app.number_input(key='rotor_rpm_limit_value').set_value(28.).run()
            self.assertFalse(app.exception)
            app.radio(key='subblock5_version').set_value('Versión 1 · Caso de inversión actual').run()
            self.assertFalse(app.exception)
            self.assertFalse(app.get('component_instance'))
            self.assertIn('CURRENT_VERSION_OK', [item.value for item in app.markdown])
            app.radio(key='subblock5_version').set_value('Versión 2 · Simulación completa').run()
            self.assertFalse(app.exception)
            self.assertEqual(app.number_input(key='rotor_rpm_limit_value').value, 28.)


if __name__ == '__main__':
    unittest.main()
