/* Quarter-hour dispatch, AC powers in kW and stored energy in kWh. */
(function(root){
 const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
 function dispatch(generation,demand,options){
  const capacity=Math.max(0,options.capacity),pcs=Math.max(0,options.pcs),eta=Math.sqrt(.9),dt=.25;
  const minimum=capacity*.1,maximum=capacity*.95;let stored=capacity*clamp(options.initial,.1,.95);
  return generation.map((raw,i)=>{const wind=Math.max(0,raw),load=Math.max(0,demand[i]),direct=Math.min(wind,load),before=stored;
   let charge=0,discharge=0;
   if(wind>load){charge=Math.min(wind-load,pcs,Math.max(0,(maximum-stored)/(eta*dt)));stored+=charge*eta*dt;}
   else{discharge=Math.min(load-wind,pcs,Math.max(0,(stored-minimum)*eta/dt));stored-=discharge/eta*dt;}
   const imported=Math.max(0,load-wind-discharge),exported=Math.max(0,wind-load-charge);
   return{wind,load,direct,charge,discharge,imported,exported,stored,before,soc:capacity?stored/capacity*100:null,battery:discharge-charge,grid:imported-exported};
  });
 }
 function interpolate(xs,ys,x){if(x<xs[0]||x>xs.at(-1))return 0;let i=0;while(i<xs.length-2&&xs[i+1]<x)i++;const t=(x-xs[i])/(xs[i+1]-xs[i]||1);return ys[i]+t*(ys[i+1]-ys[i]);}
 root.EnergyDispatch={dispatch,interpolate};
 if(typeof module!=='undefined')module.exports=root.EnergyDispatch;
})(globalThis);

if(typeof document!=='undefined'){
window.EnergyFlow=(()=>{
 const get=id=>document.getElementById('ef-'+id),box=document.querySelector('.energy-flow'),reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
 const restored=D.ui?.energyFlow||{};
 let rows=[],winds=[],index=Math.max(0,Math.min(95,Math.round(restored.index??48))),playing=restored.playing??!reduced,last=0,clock=0,visible=false,scene=null,rotor=null,renderer=null,camera=null,angle=0;
 const num=(x,d=1)=>Number(x).toLocaleString('es-CL',{minimumFractionDigits:d,maximumFractionDigits:d}),put=(id,value)=>get(id).textContent=value;
 function options(){return{capacity:+get('capacity').value,pcs:+get('pcs').value,initial:+get('initial').value/100};}
 function rebuild(){
  const s=D.scenarios[S.i],p=options(),center=s.v[S.j],span=Math.min(2,(s.v.at(-1)-s.v[0])/3);
  winds=Array.from({length:96},(_,i)=>Math.max(s.v[0],Math.min(s.v.at(-1),center+span*(.7*Math.sin(i/96*Math.PI*4-1.2)+.3*Math.sin(i/96*Math.PI*10+.5)))));
  const load=Array.from({length:96},(_,i)=>+get('load').value*(.78+.16*Math.sin(i/96*2*Math.PI-1.1)+.22*Math.exp(-(((i/4-19)/3)**2))));
  rows=EnergyDispatch.dispatch(winds.map(v=>EnergyDispatch.interpolate(s.v,s.electric,v)),load,p);
  const total=k=>rows.reduce((a,r)=>a+r[k]*.25,0);
  put('energy',num(total('wind'),0)+' kWh');put('direct',num(total('direct'),0)+' kWh');put('grid-energy',num(total('imported'),0)+' kWh importados');put('export-energy',num(total('exported'),0)+' kWh exportados');
  put('config','Curva: '+s.name.replace('Actual · ',''));
  put('assumptions','Perfil horario ilustrativo: viento oscilante entre '+num(Math.min(...winds))+' y '+num(Math.max(...winds))+' m/s, centrado en el viento de análisis ('+num(center)+' m/s), y demanda variable sobre la carga base. Potencia interpolada de la curva eléctrica seleccionada; geometría IFC independiente de la curva aerodinámica. BESS: SoC 10–95 %, eficiencia ida y vuelta 90 %, pasos de 15 min; prioridad carga → batería → exportación, sin carga desde red ni límite de conexión. La animación comprime el tiempo y no representa una medición real.');
  drawChart();paint();
 }
 function wire(id,value,reverse=false){const e=get('wire-'+id);e.dataset.active=Math.abs(value)>.01;e.dataset.direction=reverse?'reverse':'forward';e.style.animationDuration=Math.max(.45,2.5-Math.min(Math.abs(value),100)/50)+'s';}
 function paint(){if(!rows.length)return;const r=rows[index],capacity=options().capacity;
  put('clock',String(Math.floor(index/4)).padStart(2,'0')+':'+String(index%4*15).padStart(2,'0'));put('wind','VIENTO · '+num(winds[index])+' m/s');get('time').value=index;
  const mode=r.charge>.01?'charge':r.discharge>.01?'discharge':r.exported>.01?'export':r.imported>.01?'import':'balanced';
  const stories={charge:['EXCEDENTE EÓLICO','El viento abastece la carga y carga la batería.','Almacenar excedente'],discharge:['RESPALDO BESS','La batería acompaña a la generación eólica.','Cubrir demanda'],export:['EXCEDENTE DISPONIBLE','La energía sobrante se entrega a la red.','Exportar excedente'],import:['APOYO DE LA RED','La red completa la energía que requiere la carga.','Completar demanda'],balanced:['BALANCE LOCAL','La generación abastece la demanda.','Abastecer carga']};
  const [modeText,title,ems]=stories[mode];put('mode',modeText);put('title',title);put('ems',ems);
  put('story',num(r.wind)+' kW eólicos · '+num(r.direct)+' kW directos a la carga'+(r.charge>.01?' · '+num(r.charge)+' kW a almacenamiento':r.discharge>.01?' · '+num(r.discharge)+' kW desde la batería':'')+(r.imported>.01?' · '+num(r.imported)+' kW desde la red.':r.exported>.01?' · '+num(r.exported)+' kW hacia la red.':'.'));
  put('wind-value',num(r.wind)+' kW');put('load-value',num(r.load)+' kW');put('battery-value',(r.charge>.01?'→ ':r.discharge>.01?'← ':'')+num(Math.abs(r.battery))+' kW');put('grid-meter',num(Math.abs(r.grid)));put('grid-direction',r.imported>.01?'Importando':r.exported>.01?'Exportando':'Sin intercambio');
  put('soc',capacity?num(r.soc,0)+' %':'Sin BESS');put('soc-svg',capacity?num(r.soc,0)+'%':'—');put('battery-state',capacity?num(r.stored)+' / '+num(capacity,0)+' kWh · '+(r.charge>.01?'Cargando':r.discharge>.01?'Descargando':'En espera'):'Capacidad configurada en 0 kWh');
  get('battery-cells').innerHTML=Array.from({length:4},(_,i)=>'<rect x="'+(12+i*33)+'" y="13" width="25" height="69" rx="3" fill="#e4ece2" stroke="#98af98"/><rect x="'+(15+i*33)+'" y="'+(79-63*(r.soc||0)/100)+'" width="19" height="'+(63*(r.soc||0)/100)+'" rx="2" fill="#80ae78"/>').join('');
  wire('wind',r.wind);wire('load',r.load);wire('battery',r.battery,r.battery>0);wire('grid',r.grid,r.grid<0);
  const cursor=get('cursor');if(cursor){cursor.setAttribute('x1',55+index/95*1020);cursor.setAttribute('x2',55+index/95*1020);}
  get('play').textContent=playing?'Ⅱ Pausar':'▶ Reproducir';get('play').setAttribute('aria-pressed',String(playing));box.dataset.paused=String(!playing);
 }
 function drawChart(){const svg=get('chart'),max=Math.max(1,...rows.flatMap(r=>[r.wind,r.load,Math.abs(r.battery),Math.abs(r.grid)]))*1.12,y=v=>100-v/max*72,x=i=>55+i/95*1020;let html='';
  for(const v of [-max/2,0,max/2,max])html+='<line x1="55" x2="1075" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#e6ecf0"/><text x="44" y="'+(y(v)+3)+'" text-anchor="end" fill="#8293a0" font-size="10">'+num(v,0)+'</text>';
  html+='<text x="10" y="15" fill="#8293a0" font-size="10">kW</text>';
  for(const [key,color]of [['wind','#d6a343'],['load','#19344e'],['grid','#5188bd'],['battery','#6b9c71']]){const points=rows.map((r,i)=>x(i)+','+y(r[key])).join(' ');if(key==='wind')html+='<polygon points="55,100 '+points+' 1075,100" fill="'+color+'" opacity=".18"/>';html+='<polyline points="'+points+'" fill="none" stroke="'+color+'" stroke-width="2.3" stroke-linejoin="round"/>';}
  for(const h of [0,3,6,9,12,15,18,21,24])html+='<text x="'+(55+h/24*1020)+'" y="192" text-anchor="middle" fill="#8293a0" font-size="10">'+String(h).padStart(2,'0')+':00</text>';
  html+='<text x="44" y="229" text-anchor="end" fill="#6b9c71" font-size="10">SoC</text><rect x="55" y="211" width="1020" height="20" rx="3" fill="#f0f5ee"/>';
  if(options().capacity)html+='<polygon points="55,231 '+rows.map((r,i)=>x(i)+','+(231-r.soc*.2)).join(' ')+' 1075,231" fill="#8eb785" opacity=".75"/>';
  html+='<line id="ef-cursor" class="ef-chart-cursor" y1="20" y2="231"/>';svg.innerHTML=html;
 }
 function createModel(){try{
  const T=THREE,data=JSON.parse(document.getElementById('ifc-data').textContent),m=data.metadata;
  renderer=new T.WebGLRenderer({canvas:get('ifc'),alpha:true,antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));renderer.setClearColor(0,0);renderer.outputColorSpace=T.SRGBColorSpace;
  scene=new T.Scene();scene.add(new T.HemisphereLight(0xffffff,0x7890a0,2.4));const sun=new T.DirectionalLight(0xffffff,3);sun.position.set(-15,-20,35);scene.add(sun);
  rotor=new T.Group();rotor.position.fromArray(m.axis||[0,0,0]);scene.add(rotor);
  for(const p of data.meshes){const mesh=makeIfcProductMesh(p,T);if(p.rotating){mesh.position.copy(rotor.position).multiplyScalar(-1);rotor.add(mesh);}else scene.add(mesh);}
  const center=new T.Vector3().fromArray(m.bounds[0]).add(new T.Vector3().fromArray(m.bounds[1])).multiplyScalar(.5);camera=new T.PerspectiveCamera(34,1,.1,300);camera.up.set(0,0,1);camera.position.copy(center).add(new T.Vector3(31,-44,8));camera.lookAt(center);
  new ResizeObserver(()=>{const r=get('ifc').getBoundingClientRect();renderer.setSize(Math.max(1,r.width),Math.max(1,r.height),false);camera.aspect=r.width/Math.max(1,r.height);camera.updateProjectionMatrix();renderer.render(scene,camera);}).observe(get('ifc'));
 }catch(e){get('model-fallback').hidden=false;console.warn('Vista del flujo IFC:',e);}}
 function tick(t){requestAnimationFrame(tick);if(!visible||document.hidden){last=t;return;}const dt=last?Math.min((t-last)/1000,.1):0;last=t;
  if(playing){clock+=dt*+get('speed').value;if(clock>=.5){index=(index+1)%96;clock=0;paint();}}
  if(renderer&&scene&&camera&&playing&&!reduced){const s=D.scenarios[S.i],rpm=EnergyDispatch.interpolate(s.v,s.rpm,winds[index]);if(playing&&!reduced)angle+=rpm*Math.PI/30*dt*.2;rotor.rotation.z=angle;renderer.render(scene,camera);}
 }
 function init(){for(const name of ['load','capacity','pcs','initial','speed']){if(Number.isFinite(restored[name])){const control=get(name),previous=control.value;control.value=restored[name];if(!control.checkValidity())control.value=previous;}}
  for(const name of ['load','capacity','pcs','initial'])get(name).addEventListener('change',()=>{if(get(name).checkValidity())rebuild();else get(name).reportValidity();});
  get('time').oninput=()=>{index=+get('time').value;playing=false;clock=0;paint();};get('play').onclick=()=>{playing=!playing;clock=0;paint();};
  get('chart').onclick=e=>{const r=get('chart').getBoundingClientRect();index=Math.max(0,Math.min(95,Math.round(((e.clientX-r.left)/r.width*1100-55)/1020*95)));playing=false;paint();};
  new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;if(visible&&!renderer)createModel();}).observe(box);rebuild();requestAnimationFrame(tick);
 }
 return{init,update:()=>{if(rows.length)rebuild();},capture:()=>({index,playing,...Object.fromEntries(['load','capacity','pcs','initial','speed'].map(name=>[name,+get(name).value]))})};
})();
}
