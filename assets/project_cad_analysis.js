// Optional analytical panel for STEP solids; IFC-only models keep their original controls.
const Densities={...(initial.densities||{})};
function cadRows(){return !View.ready?[]:View.data.meshes.filter(p=>View.product!==null?p.id===View.product:View.layer?p.layer===View.layer:true);}
function numberCAD(v,digits=3){return Number.isFinite(v)?v.toLocaleString('es-CL',{maximumFractionDigits:digits}):'No disponible';}
function renderCADMetrics(){
 const root=$('cad-analysis');if(!View.ready||!View.data.meshes.some(p=>p.cad)){root.hidden=true;return;}root.hidden=false;
 const rows=cadRows(),s=CADMetrics.summarize(rows,Densities),scope=View.product!==null?'Pieza seleccionada':View.layer||'Ensamble completo';
 $('cad-scope').textContent=scope;
 const dims=s.dimensions||[];const cards=[['Dimensión X',numberCAD(dims[0])+' m'],['Dimensión Y',numberCAD(dims[1])+' m'],['Altura Z',numberCAD(dims[2])+' m'],
 ['Volumen de sólidos CAD',s.volume===null?'No disponible':numberCAD(s.volume,5)+' m³'],['Masa estimada',s.estimatedMass===null?'Sin densidad definida':numberCAD(s.estimatedMass,1)+' kg'+(s.massComplete?'':' · parcial')]];
 $('cad-kpis').innerHTML=cards.map(([label,value])=>'<article><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></article>').join('');
 $('cad-coverage').textContent='Volumen válido: '+s.volumeCoverage+' de '+s.count+' componentes del alcance. Masa estimada: '+s.massCoverage+' de '+s.count+'. Dimensiones: envolvente CAD X/Y/Z en los ejes del visor. Suma de ocurrencias sin unión booleana; puede haber solapes.';
 const p=View.data.meshes.find(p=>p.id===View.product);if(p){const values=CADMetrics.summarize([p],Densities);const block=$('cad-piece-metrics');if(block)block.innerHTML='<dt>Dimensiones CAD X / Y / Z</dt><dd>'+values.dimensions.map(v=>numberCAD(v)).join(' / ')+' m</dd><dt>Volumen sólido CAD</dt><dd>'+(values.volume===null?'No disponible':numberCAD(values.volume,6)+' m³')+'</dd><dt>Masa estimada · densidad ingresada</dt><dd>'+(values.estimatedMass===null?'Sin densidad definida':numberCAD(values.estimatedMass,2)+' kg')+'</dd>';}
 for(const row of document.querySelectorAll('[data-cad-layer]')){const layer=row.dataset.cadLayer,sub=CADMetrics.summarize(View.data.meshes.filter(p=>p.layer===layer),Densities);row.querySelector('[data-cad-mass]').textContent=sub.estimatedMass===null?'—':numberCAD(sub.estimatedMass,1)+' kg'+(sub.massComplete?'':' · parcial');}
}
function initCADAnalysis(){
 if(!View.data.meshes.some(p=>p.cad))return;
 const layers=[...new Set(View.data.meshes.filter(p=>p.cad).map(p=>p.layer))];
 $('cad-density-rows').innerHTML=layers.map(layer=>{const rows=View.data.meshes.filter(p=>p.layer===layer),s=CADMetrics.summarize(rows);
 return '<tr data-cad-layer="'+esc(layer)+'"><th scope="row">'+esc(layer)+'</th><td>'+s.volumeCoverage+' / '+s.count+'</td><td>'+numberCAD(s.volume,5)+'</td><td><label class="sr-only" for="density-'+layers.indexOf(layer)+'">Densidad asumida de '+esc(layer)+' en kg/m³</label><input id="density-'+layers.indexOf(layer)+'" type="number" min="0" max="100000" step="any" placeholder="Sin definir" value="'+(CADMetrics.positive(Densities[layer])?esc(Densities[layer]):'')+'" data-density="'+esc(layer)+'"></td><td data-cad-mass>—</td></tr>';
 }).join('');
 for(const input of document.querySelectorAll('[data-density]'))input.oninput=()=>{const value=Number(input.value);if(input.value!==''&&(!Number.isFinite(value)||value<0||value>100000)){input.setCustomValidity('Ingresa una densidad entre 0 y 100.000 kg/m³.');input.reportValidity();return;}input.setCustomValidity('');if(value>0)Densities[input.dataset.density]=value;else delete Densities[input.dataset.density];renderCADMetrics();remember();};
 $('cad-reset-density').onclick=()=>{for(const k of Object.keys(Densities))delete Densities[k];for(const input of document.querySelectorAll('[data-density]'))input.value='';renderCADMetrics();remember();};
 $('cad-export').onclick=()=>{const url=URL.createObjectURL(new Blob([CADMetrics.toCSV(cadRows(),Densities)],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='analisis_activo_tecnologico_'+(Meta.metadata.capacity_kw??80)+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 renderCADMetrics();
}
