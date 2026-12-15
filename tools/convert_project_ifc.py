"""Offline build of the supplied IFC; only compressed geometry is needed at runtime.
Usage: PYTHONPATH=<IfcOpenShell build environment> python tools/convert_project_ifc.py SOURCE --output data/project_turbine.json.gz
"""
import argparse,base64,collections,gzip,hashlib,json,os,time
from pathlib import Path
import numpy as np
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.unit


def ancestors(product):
    chain=[];seen=set()
    while product and product.id() not in seen:
        seen.add(product.id());chain.append(product)
        rel=getattr(product,'Decomposes',[]);product=rel[0].RelatingObject if rel else None
    return chain


def classify(chain,capacity_kw=80):
    names=[str(p.Name or '').upper() for p in chain];text=' / '.join(names)
    if capacity_kw==30:
        if any(t in text for t in ['GENERADOR','IMANES']):return 'Tren de potencia'
        if any(t in text for t in ['RODAMIENTO','CAERIA','MANGA','POLINES','MASA + EJE']):return 'Eje y soportes'
        if 'ESTATOR' in text:return 'Estator · estructura y álabes'
        if 'ASPA ROTOR' in text:return 'Rotor · palas'
        if 'ENSAMBLE ROTOR' in text:return 'Rotor · brazos'
        if any(t in text for t in ['FUNDACION','FUNDACIÓN','FUNDACIONES','DADO','PEDESTAL','ZAPATA']):return 'Fundación y morteros'
        if any(t in text for t in ['TORRE','TIRANTE','ANCLAJE','PILAR']):return 'Torre · estructura y conexiones'
        return 'Otros conjuntos IFC'
    if any(n.startswith('NACA') for n in names) or any('ENSAMBLE ASPA' in n for n in names):return 'Rotor · palas'
    if 'BRAZO' in text and 'ACOPLE BRAZO-ASPA' not in text:return 'Rotor · brazos'
    if any(t in text for t in ['ACOPLE BRAZO-ASPA','PLATO APERNADO','TRABA TUERCAS']):return 'Rotor · uniones'
    if 'ZAPATA' in text or 'FUNDACION' in text or 'FUNDACIÓN' in text:
        if 'PERNO' in text:return 'Torre · fijaciones'
        if any(t in text for t in ['HORMIG','MORTERO','CONCRETO']):return 'Fundación y morteros'
    if any(t in text for t in ['TORRE_','TORRE 12','TORRE 11','NIVEL 0,00']):return 'Torre · estructura y conexiones'
    if any(t in text for t in ['GDG1100','GDG-','CAJA_','ACOPLE_','V80_CONJUNTO','IMANES']):return 'Tren de potencia'
    if any(t in text for t in ['RODAMIENTO','EJE 12IN','MUÑON','MUNON','COLLAR PARTIDO','RB-','ESTRUCTURA TRANSMISION']):return 'Eje y soportes'
    return 'Otros conjuntos IFC'


def enc(array,dtype):return base64.b64encode(np.asarray(array,dtype=dtype).tobytes()).decode('ascii')


def convert(source,output,capacity_kw=80):
    started=time.time();f=ifcopenshell.open(str(source));products={p.id():p for p in f.by_type('IfcProduct') if p.Representation}
    settings=ifcopenshell.geom.settings();settings.set(settings.USE_WORLD_COORDS,True);settings.set('mesher-linear-deflection',.001)
    iterator=ifcopenshell.geom.iterator(settings,f,min(4,os.cpu_count() or 1));meshes=[];seen=set();failures=[];blade_points=collections.defaultdict(list)
    if not iterator.initialize():raise ValueError('No se pudo iniciar la geometría IFC.')
    while True:
        shape=iterator.get();p=products.get(shape.id)
        if p:
            seen.add(p.id());g=shape.geometry;vertices=np.asarray(g.verts,dtype=np.float64).reshape(-1,3);faces=np.asarray(g.faces,dtype=np.uint32).reshape(-1,3)
            if not len(vertices) or not len(faces):failures.append(dict(id=p.id(),name=p.Name,reason='Geometría vacía'))
            else:
                chain=ancestors(p);layer=classify(chain,capacity_kw);materials=[]
                for material in g.materials:
                    try:rgb=[float(material.diffuse.r()),float(material.diffuse.g()),float(material.diffuse.b())]
                    except Exception:rgb=[.65,.68,.7]
                    materials.append(dict(rgb=rgb,opacity=1))
                if not materials:materials=[dict(rgb=[.65,.68,.7],opacity=1)]
                ids=np.asarray(g.material_ids)
                if len(ids)!=len(faces):ids=np.zeros(len(faces),dtype=int)
                groups=[dict(material=min(max(0,int(i)),len(materials)-1),indices=enc(faces[ids==i],'<u4')) for i in sorted(set(ids.tolist()))]
                parent=str(chain[1].Name or '') if len(chain)>1 else str(p.Name or '')
                meshes.append(dict(id=p.id(),guid=p.GlobalId,name=str(p.Name or ''),assembly=parent,path=[str(a.Name or '') for a in chain],type=p.is_a(),layer=layer,vertices=vertices,groups=groups,materials=materials,vertexCount=len(vertices),triangleCount=len(faces)))
                blade=next((a for a in chain if 'ENSAMBLE ASPA' in str(a.Name or '').upper()),None)
                if blade:blade_points[blade.id()].append(vertices)
                elif capacity_kw==30 and layer=='Rotor · palas':blade_points['rotor'].append(vertices)
            if len(seen)%100==0:print('GEOMETRY',len(seen),'/',len(products),'seconds',round(time.time()-started,1),flush=True)
        if not iterator.next():break
    failures.extend(dict(id=p.id(),name=p.Name,reason='Sin geometría convertida') for p in products.values() if p.id() not in seen)
    if not meshes:raise ValueError('No hay mallas convertidas.')
    vertical=int(np.argmax(np.ptp(np.concatenate(next(iter(blade_points.values()))),axis=0))) if blade_points else 2
    rotation=np.eye(3)
    if vertical==1:rotation=np.array([[1,0,0],[0,0,-1],[0,1,0]],float)
    elif vertical==0:rotation=np.array([[0,0,-1],[0,1,0],[1,0,0]],float)
    lows=[];highs=[]
    for mesh in meshes:
        mesh['vertices']=mesh['vertices']@rotation.T;lows.append(mesh['vertices'].min(0));highs.append(mesh['vertices'].max(0))
    low=np.min(lows,axis=0);high=np.max(highs,axis=0);translation=np.array([-(low[0]+high[0])/2,-(low[1]+high[1])/2,-low[2]])
    for mesh in meshes:
        v=mesh['vertices']+translation;mesh['bounds']=[v.min(0).tolist(),v.max(0).tolist()];mesh['vertices']=enc(v,'<f4')
    sha=hashlib.sha256()
    with source.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):sha.update(block)
    counts=collections.Counter(m['layer'] for m in meshes)
    metadata=dict(capacity_kw=capacity_kw,filename=source.name,sha256=sha.hexdigest(),schema=f.schema,sourceType='IFC',units='m',sourceUnitScale=ifcopenshell.util.unit.calculate_unit_scale(f),products=len(products),meshes=len(meshes),vertices=sum(m['vertexCount'] for m in meshes),triangles=sum(m['triangleCount'] for m in meshes),bounds=[(low+translation).tolist(),(high+translation).tolist()],converter='IfcOpenShell '+ifcopenshell.version,coordinateTransform=dict(rotation=rotation.tolist(),translation=translation.tolist(),sourceVerticalAxis=vertical),classification='Agrupación por nombres de conjuntos IFC; sin correspondencia automática a categorías financieras.',omitted=failures)
    result=dict(metadata=metadata,layers=[dict(name=k,count=v) for k,v in counts.items()],meshes=meshes)
    output.parent.mkdir(parents=True,exist_ok=True);raw=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode()
    output.write_bytes(gzip.compress(raw,compresslevel=9,mtime=0));output.with_suffix('').with_suffix('.audit.json').write_text(json.dumps(dict(metadata=metadata,layers=result['layers']),ensure_ascii=False,indent=2))
    print('COMPLETE',json.dumps(metadata,ensure_ascii=False),'BYTES',output.stat().st_size,'SECONDS',round(time.time()-started,1),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source',type=Path);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--capacity-kw',type=int,choices=[30,80],default=80);args=parser.parse_args();convert(args.source,args.output,args.capacity_kw)
