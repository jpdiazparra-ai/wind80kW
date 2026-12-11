"""The simulator must display every mesh from the audited current IFC."""
import base64
import gzip
import json
from pathlib import Path
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


class SimulationIfcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = json.loads(gzip.decompress((ROOT / 'data/project_turbine.json.gz').read_bytes()))
        cls.model = json.loads((ROOT / 'simulation_v2/data/ifc_80kw_mesh.json').read_text())

    def test_current_source_and_complete_geometry_are_preserved(self):
        self.assertEqual(self.model['metadata']['sha256'], self.source['metadata']['sha256'])
        original = {p['guid']: p for p in self.source['meshes']}
        self.assertEqual(len(self.model['meshes']), len(original))
        for mesh in self.model['meshes']:
            for key in ('vertices', 'groups', 'materials', 'bounds'):
                self.assertEqual(mesh[key], original[mesh['guid']][key])

    def test_visible_layers_and_rotor_axis_match_geometry(self):
        model = self.model
        self.assertEqual(sum(l['count'] for l in model['layers']), len(model['meshes']))
        self.assertTrue(all(l['defaultVisible'] for l in model['layers']))
        self.assertTrue(any(l['name'].startswith('Torre:') for l in model['layers']))
        self.assertTrue(any(l['name'] == 'Fundación y morteros' for l in model['layers']))
        for mesh in model['meshes']:
            self.assertEqual(mesh['rotating'], mesh['layer'].startswith('Rotor:')
                             or mesh['layer'] == 'Otros conjuntos IFC')
        rotor_layers = {l['name']: l['rotating'] for l in model['layers']}
        self.assertTrue(rotor_layers['Rotor: brazos'])
        self.assertTrue(rotor_layers['Otros conjuntos IFC'])
        shaft = next(p for p in model['meshes'] if p['assembly'] == 'EJE 12IN SCH80 ASTM A53B')
        points = np.frombuffer(base64.b64decode(shaft['vertices']), dtype='<f4').reshape(-1, 3)
        center = (points.min(axis=0) + points.max(axis=0)) / 2
        np.testing.assert_allclose(model['metadata']['axis'][:2], center[:2], atol=1e-6)


if __name__ == '__main__':
    unittest.main()
