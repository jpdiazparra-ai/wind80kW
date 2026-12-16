"""Offline converter check; CAD libraries are optional for app installations."""
import importlib.util
import unittest
import tempfile
import gzip
import json
from pathlib import Path

@unittest.skipUnless(importlib.util.find_spec('OCP'), 'Optional CAD build environment')
class StepConversionTests(unittest.TestCase):
    def test_box_dimensions_and_volume_are_in_meters_without_invented_mass(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
        from tools.convert_project_step import convert
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'box.step'; output=Path(tmp)/'box.json.gz'
            writer=STEPControl_Writer(); writer.Transfer(BRepPrimAPI_MakeBox(2000.,3000.,4000.).Shape(),STEPControl_AsIs); writer.Write(str(source))
            convert(source,output)
            data=json.loads(gzip.decompress(output.read_bytes()));meta=data['metadata']
            self.assertAlmostEqual(meta['cad']['volume_m3'],24.,places=7)
            self.assertEqual(meta['units'],'m'); self.assertIsNone(meta['cad']['mass_kg'])
            dimensions=[b-a for a,b in zip(*meta['bounds'])]
            for actual,expected in zip(dimensions,[2,3,4]): self.assertAlmostEqual(actual,expected,places=7)
            self.assertEqual(meta['cad']['volumeCoverage'],1)

if __name__=='__main__':unittest.main()
