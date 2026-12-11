"""Adapt the audited project IFC geometry to the version 2 viewer schema."""
import argparse
import base64
import collections
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def update(source):
    model = json.loads(gzip.decompress((ROOT / 'data/project_turbine.json.gz').read_bytes()))
    meta = model['metadata']
    if hashlib.sha256(source.read_bytes()).hexdigest() != meta['sha256']:
        raise ValueError('Primero convierte este IFC con tools/convert_project_ifc.py.')
    names = {
        'Rotor · brazos': 'Rotor: brazos',
        'Rotor · palas': 'Rotor: palas',
        'Rotor · uniones': 'Rotor: uniones',
        'Torre · estructura y conexiones': 'Torre: montantes y riostras',
        'Torre · fijaciones': 'Pernos y fijaciones de torre',
    }
    for mesh in model['meshes']:
        layer = names.get(mesh['layer'], mesh['layer'])
        if layer == 'Eje y soportes':
            layer = ('Rotor: buje y eje' if mesh['assembly'] == 'EJE 12IN SCH80 ASTM A53B'
                     else 'Cabezal y soportes nuevos')
        mesh['layer'] = layer
        # Tensor cables and fairings in Otros conjuntos IFC belong to the rotor.
        # They must share the arms' rotation to preserve their IFC alignment.
        mesh['rotating'] = layer.startswith('Rotor:') or layer == 'Otros conjuntos IFC'
        mesh['props'] = {'Nombre IFC': mesh['name'], 'Conjunto IFC': mesh['assembly'],
                         'Cantidad': 'No declarada', 'Peso total': 'Sin dato'}
    layers = collections.defaultdict(list)
    for mesh in model['meshes']:
        layers[mesh['layer']].append(mesh)
    model['layers'] = [dict(name=name, count=len(parts), defaultVisible=True,
                            rotating=all(p['rotating'] for p in parts),
                            color=parts[0]['materials'][0]['rgb'])
                       for name, parts in layers.items()]
    shaft = next(p for p in model['meshes'] if p['assembly'] == 'EJE 12IN SCH80 ASTM A53B')
    axis = np.mean(np.asarray(shaft['bounds']), axis=0)
    blades = np.concatenate([np.frombuffer(base64.b64decode(p['vertices']), dtype='<f4').reshape(-1, 3)
                             for p in model['meshes'] if p['layer'] == 'Rotor: palas'])
    diameter = float(2 * np.max(np.linalg.norm(blades[:, :2] - axis[:2], axis=1)))
    height = float(np.ptp(blades[:, 2]))
    meta.update(label='Ensamble 80 kW · IFC', axis=[float(axis[0]), float(axis[1]), 0],
                diameter=diameter, bladeHeight=height, bladeCount=3, chord=None,
                sweptArea=diameter * height, generatorDeclaredKW=None, gearRatioDeclared=None,
                defaultOffer='IFC', missingGeometryGroups=[],
                offers={'IFC': dict(label='IFC · Ensamble 03-12-26', meshes=meta['meshes'],
                                    description='Ensamble completo suministrado · rotor, torre y morteros')})
    target = ROOT / 'simulation_v2/data/ifc_80kw_mesh.json'
    target.write_text(json.dumps(model, ensure_ascii=False, separators=(',', ':'), allow_nan=False))
    print(f"Actualizado: {meta['meshes']} mallas · SHA-256 {meta['sha256']}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    update(parser.parse_args().source)
