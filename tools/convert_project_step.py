"""Offline STEP assembly conversion. No CAD dependency is required by the app.

Run with the optional environment in requirements-step.txt. Dimensions and volumes
come from CAD BReps, never from bounding-box volume or display tessellation.
"""
import argparse
import base64
import collections
import gzip
import hashlib
import itertools
import json
import math
import re
from pathlib import Path
import time
import numpy as np
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.IFSelect import IFSelect_RetDone
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label
try:
    from OCP.TDF import TDF_LabelSequence
except ImportError:
    from OCP.collections import Sequence_TDF_Label as TDF_LabelSequence
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorType
from OCP.Quantity import Quantity_Color
from OCP.TopLoc import TopLoc_Location
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID, TopAbs_REVERSED
from OCP.TopoDS import TopoDS
from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.BRepCheck import BRepCheck_Analyzer


def label_name(label):
    attr = TDataStd_Name()
    return attr.Get().ToExtString() if label.FindAttribute(TDataStd_Name.GetID_s(), attr) else ''


def classify(path):
    text=' / '.join(path).upper()
    if 'ENSAMBLE ASPA' in text or 'NACA' in text: return 'Rotor · palas'
    if 'BRAZO' in text and 'ACOPLE BRAZO-ASPA' not in text: return 'Rotor · brazos'
    if any(x in text for x in ('ACOPLE BRAZO-ASPA','PLATO APERNADO','TRABA TUERCAS')): return 'Rotor · uniones'
    if any(x in text for x in ('HORMIG','MORTERO','CONCRETO')): return 'Fundación y morteros'
    if any(x in text for x in ('TORRE','EMPALME','DIAGONAL','MONTANTE','HORIZONTAL','ZAPATA','FUNDACION')):
        return 'Torre · fijaciones' if any(x in text for x in ('PERNO','TUERCA','ARANDELA')) else 'Torre · estructura y conexiones'
    if any(x in text for x in ('GDG1100','GDG-','CAJA_','ACOPLE_','V80_CONJUNTO','IMANES','GENERADOR','CP-')): return 'Tren de potencia'
    if any(x in text for x in ('RODAMIENTO','EJE 12IN','MUÑON','MUNON','COLLAR PARTIDO','RB-','ESTRUCTURA TRANSMISION')): return 'Eje y soportes'
    return 'Otros conjuntos STEP'


def enc(value, dtype):
    return base64.b64encode(np.asarray(value, dtype=dtype).tobytes()).decode('ascii')


def convert(source, output):
    raw=source.read_bytes()
    length_units=re.findall(rb'LENGTH_UNIT\s*\(\s*\)\s*NAMED_UNIT\s*\(\s*\*\s*\)\s*SI_UNIT\s*\(\s*([^)]*)\)',raw)
    if not length_units or any(re.sub(rb'\s+',b'',u)!=b'.MILLI.,.METRE.' for u in length_units):
        raise ValueError('Este conversor exige unidades STEP explícitas en milímetros; revisar unidades antes de convertir.')
    start=time.time();doc=TDocStd_Document(TCollection_ExtendedString('MDTV-XCAF'))
    reader=STEPCAFControl_Reader();reader.SetColorMode(True);reader.SetNameMode(True);reader.SetPropsMode(True)
    if reader.ReadFile(str(source)) != IFSelect_RetDone: raise ValueError('No se pudo leer STEP.')
    reader.Reader().SetSystemLengthUnit(1.0)  # OCCT model coordinates in millimeters.
    if not reader.Transfer(doc): raise ValueError('No se pudo transferir STEP al documento CAD.')
    shape_tool=XCAFDoc_DocumentTool.ShapeTool_s(doc.Main());color_tool=XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    roots=TDF_LabelSequence();shape_tool.GetFreeShapes(roots)
    print('READ',roots.Length(),'roots','seconds',round(time.time()-start,1),flush=True)
    leaves=[]
    def visit(label, location, path, trail):
        if len(trail)>100: raise ValueError('Jerarquía STEP cíclica o excesiva.')
        ref=TDF_Label();is_ref=shape_tool.GetReferredShape_s(label,ref)
        definition=ref if is_ref else label
        name=label_name(definition) or label_name(label) or 'Componente STEP'
        world=location.Multiplied(shape_tool.GetLocation_s(label))
        children=TDF_LabelSequence();shape_tool.GetComponents_s(definition,children)
        if children.Length():
            for i in range(1,children.Length()+1): visit(children.Value(i),world,path+[name],trail+[i])
        else:
            shape=shape_tool.GetShape_s(definition)
            if shape.IsNull(): return
            # Definition geometry carries its own location; leaf occurrence adds world placement.
            shape=shape.Moved(world)
            color=Quantity_Color();rgb=[.65,.68,.70]
            for ct in (XCAFDoc_ColorType.XCAFDoc_ColorSurf,XCAFDoc_ColorType.XCAFDoc_ColorGen):
                if color_tool.GetColor(shape,ct,color):
                    rgb=[color.Red(),color.Green(),color.Blue()];break
            leaves.append((shape,name,path+[name],'.'.join(map(str,trail)),rgb))
    for i in range(1,roots.Length()+1): visit(roots.Value(i),TopLoc_Location(),[],[i])
    print('OCCURRENCES',len(leaves),flush=True)
    meshes=[];omitted=[]
    for index,(shape,name,path,entry,rgb) in enumerate(leaves,1):
        # Repeated components share definitions; local triangulations are reused by OCCT.
        mesher=BRepMesh_IncrementalMesh(shape,1.0,False,.25,True)
        if not mesher.IsDone(): raise ValueError('No se pudo triangular '+name)
        points=[];indices=[];face_it=TopExp_Explorer(shape,TopAbs_FACE)
        while face_it.More():
            face=(getattr(TopoDS,'Face_s',None) or TopoDS.Face)(face_it.Current());loc=TopLoc_Location();tri=BRep_Tool.Triangulation_s(face,loc)
            if tri is not None:
                offset=len(points);transform=loc.Transformation()
                for j in range(1,tri.NbNodes()+1):
                    p=tri.Node(j).Transformed(transform);points.append([p.X(),p.Y(),p.Z()])
                for j in range(1,tri.NbTriangles()+1):
                    a,b,c=tri.Triangle(j).Get()
                    if face.Orientation()==TopAbs_REVERSED: b,c=c,b
                    indices.append([offset+a-1,offset+b-1,offset+c-1])
            face_it.Next()
        if not points or not indices:
            omitted.append(dict(id=index,name=name,reason='Sin caras triangulables'));continue
        box=Bnd_Box();BRepBndLib.AddOptimal_s(shape,box,False,False);bounds=np.array([[p.X(),p.Y(),p.Z()] for p in (box.CornerMin(),box.CornerMax())])*.001
        solid_it=TopExp_Explorer(shape,TopAbs_SOLID);solid_count=0
        while solid_it.More():solid_count+=1;solid_it.Next()
        valid=bool(BRepCheck_Analyzer(shape).IsValid());volume=None;centroid=None
        if solid_count and valid:
            props=GProp_GProps();BRepGProp.VolumeProperties_s(shape,props,True)
            value=props.Mass()*1e-9
            if math.isfinite(value) and value>0:
                volume=value;c=props.CentreOfMass();centroid=[c.X()*.001,c.Y()*.001,c.Z()*.001]
        surface=GProp_GProps();BRepGProp.SurfaceProperties_s(shape,surface)
        v=np.asarray(points)*.001
        meshes.append(dict(id=index,guid='STEP:'+entry,name=name,assembly=path[-2] if len(path)>1 else name,
            path=list(reversed(path)),type='STEP BRep',layer=classify(path),vertices=v,
            groups=[dict(material=0,indices=enc(indices,'<u4'))],materials=[dict(rgb=rgb,opacity=1)],
            vertexCount=len(v),triangleCount=len(indices),bounds=bounds.tolist(),
            cad=dict(volume_m3=volume,surface_m2=surface.Mass()*1e-6,solidCount=solid_count,valid=valid,
                volumeStatus='closed_valid_brep' if volume is not None else 'not_available',centroid_m=centroid,
                mass_kg=None,density_kg_m3=None,material=None)))
        if index%100==0: print('CONVERT',index,'/',len(leaves),'seconds',round(time.time()-start,1),flush=True)
    if not meshes: raise ValueError('No se obtuvo geometría.')
    low=np.min([m['bounds'][0] for m in meshes],axis=0);high=np.max([m['bounds'][1] for m in meshes],axis=0)
    vertical=int(np.argmax(high-low));rotation=np.eye(3)
    if vertical==1:rotation=np.array([[1,0,0],[0,0,-1],[0,1,0]],float)
    elif vertical==0:rotation=np.array([[0,0,-1],[0,1,0],[1,0,0]],float)
    for m in meshes:
        m['vertices']=m['vertices']@rotation.T
        corners=np.array(list(itertools.product(*zip(*m['bounds']))))@rotation.T
        m['bounds']=[corners.min(0).tolist(),corners.max(0).tolist()]
    low=np.min([m['bounds'][0] for m in meshes],axis=0);high=np.max([m['bounds'][1] for m in meshes],axis=0)
    translation=np.array([-(low[0]+high[0])/2,-(low[1]+high[1])/2,-low[2]])
    for m in meshes:
        m['vertices']=enc(m['vertices']+translation,'<f4');m['bounds']=(np.array(m['bounds'])+translation).tolist()
        if m['cad']['centroid_m'] is not None: m['cad']['centroid_m']=(np.array(m['cad']['centroid_m'])@rotation.T+translation).tolist()
    counts=collections.Counter(m['layer'] for m in meshes)
    metadata=dict(capacity_kw=80,filename=source.name,sha256=hashlib.sha256(source.read_bytes()).hexdigest(),schema='STEP AP214',sourceType='STEP',units='m',sourceUnitScale=.001,
        products=len(leaves),meshes=len(meshes),vertices=sum(m['vertexCount'] for m in meshes),triangles=sum(m['triangleCount'] for m in meshes),bounds=[(low+translation).tolist(),(high+translation).tolist()],
        converter='OpenCascade / cadquery-ocp 8.0.1.1.0',coordinateTransform=dict(rotation=rotation.tolist(),translation=translation.tolist(),sourceVerticalAxis=vertical),
        classification='Agrupación por nombres de conjuntos STEP; sin correspondencia automática a categorías financieras.',omitted=omitted,
        cad=dict(volume_m3=sum(m['cad']['volume_m3'] or 0 for m in meshes),volumeCoverage=sum(m['cad']['volume_m3'] is not None for m in meshes),
            mass_kg=None,massSource='not_provided',materialSource='not_provided',volumeMethod='OpenCascade BRepGProp · sólidos cerrados y BRep válido · suma de ocurrencias, sin unión booleana',
            dimensionsMethod='Envolventes CAD BRep en ejes del visor; no son cotas de fabricación'))
    layers=[]
    for name,count in counts.items():
        rows=[m for m in meshes if m['layer']==name]
        layers.append(dict(name=name,count=count,volume_m3=sum(m['cad']['volume_m3'] or 0 for m in rows),volumeCoverage=sum(m['cad']['volume_m3'] is not None for m in rows),
            bounds=[np.min([m['bounds'][0] for m in rows],axis=0).tolist(),np.max([m['bounds'][1] for m in rows],axis=0).tolist()]))
    result=dict(metadata=metadata,layers=layers,meshes=meshes);output.parent.mkdir(parents=True,exist_ok=True)
    output.write_bytes(gzip.compress(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),compresslevel=9,mtime=0))
    output.with_suffix('').with_suffix('.audit.json').write_text(json.dumps(dict(metadata=metadata,layers=layers),ensure_ascii=False,indent=2))
    print('COMPLETE',json.dumps(metadata,ensure_ascii=False),'seconds',round(time.time()-start,1),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source',type=Path);parser.add_argument('--output',required=True,type=Path);args=parser.parse_args();convert(args.source,args.output)
