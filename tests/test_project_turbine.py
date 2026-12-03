import base64
import gzip
import json
from pathlib import Path
import unittest
import numpy as np
from project_turbine_view import ROOT,MODEL,AUDIT,build_turbine_html

class ProjectTurbineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.model=json.loads(gzip.decompress(MODEL.read_bytes()))
    def test_audit_matches_exact_source_and_every_geometry_is_retained(self):
        data=self.model;meta=data['metadata'];audit=json.loads(AUDIT.read_text())
        self.assertEqual(meta,audit['metadata']);self.assertEqual(meta['filename'],'ENSAMBLE TURBINA 80KW 03-12-26.IFC')
        self.assertEqual(meta['sha256'],'6116b63efda18b127d7141ef4b98d569d3dac44d6e1c46c2042d9f16d448db9b')
        rotation=np.asarray(meta['coordinateTransform']['rotation']);np.testing.assert_allclose(rotation.T@rotation,np.eye(3));self.assertAlmostEqual(np.linalg.det(rotation),1.)
        self.assertEqual(meta['products'],2082);self.assertEqual(meta['meshes'],len(data['meshes']));self.assertEqual(meta['omitted'],[])
        self.assertEqual(sum(l['count'] for l in data['layers']),2082)
        self.assertTrue(any(l['name'].startswith('Torre') for l in data['layers']))
    def test_mesh_buffers_indices_units_and_bounds_are_valid(self):
        vertices=triangles=0
        for product in self.model['meshes']:
            v=np.frombuffer(base64.b64decode(product['vertices']),dtype='<f4').reshape(-1,3);self.assertTrue(np.isfinite(v).all())
            self.assertEqual(len(v),product['vertexCount']);vertices+=len(v)
            for group in product['groups']:
                faces=np.frombuffer(base64.b64decode(group['indices']),dtype='<u4');self.assertEqual(len(faces)%3,0);self.assertLess(faces.max(),len(v));triangles+=len(faces)//3
                self.assertLess(group['material'],len(product['materials']))
        self.assertEqual(vertices,self.model['metadata']['vertices']);self.assertEqual(triangles,self.model['metadata']['triangles']);self.assertEqual(self.model['metadata']['units'],'m')
    def test_runtime_uses_compressed_geometry_without_external_files_or_converter(self):
        html=build_turbine_html('test-channel');self.assertTrue('new DecompressionStream' in html);self.assertTrue('section:\'turbine\'' in html);self.assertFalse('__TURBINE_VIEWER__' in html)
        self.assertFalse('<script src=' in html);self.assertFalse('file:///Users/' in html)
        self.assertTrue('ENSAMBLE TURBINA 80KW 03-12-26.IFC' in html)

if __name__=='__main__':unittest.main()
