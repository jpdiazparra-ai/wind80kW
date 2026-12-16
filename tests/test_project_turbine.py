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
        self.assertTrue('ENSAMBLE TURBINA 80KW step.STEP' in html)

class Project30TurbineTests(unittest.TestCase):
    def test_30kw_and_joint_geometries_use_their_sources_at_original_scale(self):
        from project_turbine_view import MODEL_30,combined_geometry
        data=json.loads(gzip.decompress(MODEL_30.read_bytes()))
        self.assertEqual(data['metadata']['sha256'],'b00d2372bc30535c767bbe22c5641578fa565529840bfed0575c2efadd55ca0a')
        self.assertEqual(data['metadata']['meshes'],941)
        self.assertEqual(data['metadata']['omitted'],[])
        first=json.loads(gzip.decompress(MODEL.read_bytes()))
        combined=combined_geometry([(80,first),(30,data)])
        self.assertEqual(len(combined['meshes']),3023)
        self.assertEqual(len({p['id'] for p in combined['meshes']}),3023)
        for capacity,source in [(80,first),(30,data)]:
            expected={p['id']:p for p in source['meshes']}
            for product in combined['meshes']:
                if product['capacity_kw']!=capacity:continue
                original=expected[product['originalId']]
                np.testing.assert_allclose(np.diff(np.array(product['bounds']),axis=0),np.diff(np.array(original['bounds']),axis=0),atol=1e-8)
        html=build_turbine_html('joint-test','both')
        self.assertIn('MODELO 30KW IMELSA-GRUPOEC 10-12-26.IFC',html)
        self.assertIn('ENSAMBLE TURBINA 80KW step.STEP',html)
        self.assertIn('Turbinas 80 y 30 kW',html)

class ProjectStepTurbineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from project_turbine_view import MODEL_STEP
        cls.data=json.loads(gzip.decompress(MODEL_STEP.read_bytes()))

    def test_exact_step_source_units_volume_and_mass_provenance(self):
        from project_turbine_view import AUDIT_STEP,MODEL_STEP,model_paths
        data=self.data;meta=data['metadata']
        self.assertEqual(model_paths(80)[0],MODEL_STEP)
        self.assertEqual(meta,json.loads(AUDIT_STEP.read_text())['metadata'])
        self.assertEqual(meta['sourceType'],'STEP');self.assertEqual(meta['sourceUnitScale'],.001)
        self.assertEqual(meta['sha256'],'0c04d20dcdafbb87af985371047d8b0816e32e23da87d55a764aa9f532dd6ca4')
        self.assertEqual(meta['meshes'],855)
        self.assertEqual(meta['filename'],'ENSAMBLE TURBINA 80KW step.STEP')
        self.assertEqual(meta['meshes'],len(data['meshes']))
        self.assertEqual(meta['products'],len(data['meshes'])+len(meta['omitted']))
        self.assertEqual(len({p['guid'] for p in data['meshes']}),len(data['meshes']))
        covered=[p for p in data['meshes'] if p['cad']['volume_m3'] is not None]
        self.assertEqual(len(covered),meta['cad']['volumeCoverage'])
        self.assertAlmostEqual(sum(p['cad']['volume_m3'] for p in covered),meta['cad']['volume_m3'])
        self.assertIsNone(meta['cad']['mass_kg']);self.assertEqual(meta['cad']['massSource'],'not_provided')
        for p in covered:
            self.assertTrue(p['cad']['valid']);self.assertGreater(p['cad']['solidCount'],0)
            self.assertGreater(p['cad']['volume_m3'],0)
            self.assertIsNone(p['cad']['mass_kg']);self.assertIsNone(p['cad']['density_kg_m3'])

    def test_mesh_coordinates_respect_cad_bounds_and_export_includes_analysis(self):
        for p in self.data['meshes']:
            vertices=np.frombuffer(base64.b64decode(p['vertices']),dtype='<f4').reshape(-1,3)
            self.assertTrue(np.isfinite(vertices).all());self.assertEqual(len(vertices),p['vertexCount'])
            low,high=np.asarray(p['bounds'])
            self.assertTrue((vertices>=low-2e-5).all(),p['name'])
            self.assertTrue((vertices<=high+2e-5).all(),p['name'])
        html=build_turbine_html('step-test')
        for marker in ('id="cad-analysis"','id="cad-export"','id="cad-density-rows"','Densidad asumida','CADMetrics.summarize'):
            self.assertIn(marker,html)
        for marker in ('__CAD_STYLE__','__CAD_ANALYSIS__','__CAD_METRICS__'):
            self.assertNotIn(marker,html)


if __name__=='__main__':unittest.main()
