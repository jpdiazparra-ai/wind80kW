/* CAD-derived volumes and dimensions. Densities are explicit user assumptions. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.CADMetrics=api;})(typeof globalThis!=='undefined'?globalThis:this,()=>{
'use strict';
const positive=v=>typeof v==='number'&&Number.isFinite(v)&&v>0;
function summarize(meshes,densities={}){
 const low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];let volume=0,coverage=0,mass=0,massCoverage=0;
 for(const mesh of meshes){mesh.bounds[0].forEach((v,i)=>{low[i]=Math.min(low[i],v);high[i]=Math.max(high[i],mesh.bounds[1][i]);});const v=mesh.cad?.volume_m3;
  if(positive(v)){volume+=v;coverage++;const rho=densities[mesh.layer];if(positive(rho)){mass+=v*rho;massCoverage++;}}}
 return {count:meshes.length,dimensions:meshes.length?high.map((v,i)=>v-low[i]):null,volume:coverage?volume:null,volumeCoverage:coverage,
  estimatedMass:massCoverage?mass:null,massCoverage,massComplete:meshes.length>0&&massCoverage===meshes.length};
}
function csvCell(value){let s=String(value??'');if(/^[=+@\-]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';}
function toCSV(meshes,densities={}){
 const rows=[['ID CAD','Componente','Conjunto','Dimensión X (m)','Dimensión Y (m)','Dimensión Z (m)','Volumen CAD (m³)','Densidad asumida (kg/m³)','Masa estimada (kg)','Origen de masa']];
 for(const m of meshes){const s=summarize([m],densities);rows.push([m.guid,m.name,m.layer,...s.dimensions,m.cad?.volume_m3??'',positive(densities[m.layer])?densities[m.layer]:'',s.estimatedMass??'',s.estimatedMass===null?'No disponible':'Estimación: volumen CAD × densidad ingresada']);}
 return '\uFEFF'+rows.map(r=>r.map(csvCell).join(';')).join('\r\n');
}
return {summarize,toCSV,positive};
});
