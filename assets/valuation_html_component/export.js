'use strict';
let args=null,busy=false;
const button=document.getElementById('export'),status=document.getElementById('status');
const send=(type,data={})=>parent.postMessage({isStreamlitMessage:true,type,...data},'*');
const safeJSON=value=>JSON.stringify(value).replace(/</g,'\\u003c').replace(/>/g,'\\u003e').replace(/&/g,'\\u0026').replace(/\u2028/g,'\\u2028').replace(/\u2029/g,'\\u2029');
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const unpack=value=>new TextDecoder().decode(Uint8Array.from(atob(value),c=>c.charCodeAt(0)));
function activeTab(){
 const doc=parent.document,root=doc.querySelector('.st-key-option4_valuation80');if(!root)return null;
 const lists=[...root.querySelectorAll('[role="tablist"]')];
 const list=lists.find(el=>{const labels=[...el.querySelectorAll('[role="tab"]')].map(t=>t.textContent.trim());return labels.length===args.tabs.length&&args.tabs.every(t=>labels.includes(t))});
 const tab=list?.querySelector('[role="tab"][aria-selected="true"]');
 const panel=tab&&doc.getElementById(tab.getAttribute('aria-controls'));
 return panel?{name:tab.textContent.trim(),panel}:null;
}
function ready(){return !!args&&!!parent.document.querySelector('[data-valuation-export-complete="'+args.metadata.renderId+'"]')}
function update(){if(!args||busy)return;const active=activeTab();button.disabled=!active||!ready();button.title=!ready()?'Esperando a que se complete la carga de la vista':active?'Descargar todo el contenido de '+active.name:'Selecciona una pestaña del caso de 80 kW';}
let observer=null;
window.addEventListener('message',e=>{if(e.source!==parent||e.data?.type!=='streamlit:render')return;args=e.data.args;update();if(!observer){observer=new MutationObserver(update);observer.observe(parent.document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['aria-selected']})}});
function widgetText(source){
 const text=el=>(el?.innerText||el?.textContent||'').trim();
 const label=text(source.querySelector('[data-testid="stWidgetLabel"]'));
 let value='';
 const checked=[...source.querySelectorAll('input:checked')];
 if(checked.length)value=checked.map(el=>text(el.closest('label'))||'Sí').join(' · ');
 else if(source.querySelector('input[type="checkbox"]'))value='No';
 else if(source.querySelector('[role="slider"]'))value=[...source.querySelectorAll('[role="slider"]')].map(el=>el.getAttribute('aria-valuetext')||el.getAttribute('aria-valuenow')).join(' — ');
 else if(source.querySelector('button[aria-pressed="true"]'))value=[...source.querySelectorAll('button[aria-pressed="true"]')].map(text).join(' · ');
 else if(source.querySelector('[role="combobox"]')){const combo=source.querySelector('[role="combobox"]');value=combo.value||text(combo);if(!value)value=text(source).replace(label,'').trim();}
 else value=[...source.querySelectorAll('input,textarea,select')].map(el=>el.value).filter(Boolean).join(' · ');
 return '<div class="export-control"><b>'+escape(label||'Selección')+'</b><span>'+escape(value||text(source).replace(label,'').trim())+'</span></div>';
}
function snapshot(active){
 const root=active.panel.cloneNode(true),plots=[];
 // Replace virtualized native grids with every source row, in its original place.
 for(const marker of [...root.querySelectorAll('[data-valuation-export]')]){
  const kind=marker.dataset.valuationExport,holder=marker.closest('[class*="st-key-v80_export_'+kind+'_"]');
  if(!holder)throw Error('No se encontró el bloque completo de '+kind);
  const html=unpack(marker.dataset.payload);
  if(kind==='table')holder.outerHTML='<div class="export-table">'+html+'</div>';
  else{const figure=JSON.parse(html),id='export-plot-'+plots.length;plots.push({id,...figure});holder.outerHTML='<div class="export-plot" id="'+id+'"></div>';}
 }
 // Retain active controls as read-only context; offline graphs stay interactive.
 const selector=['stSelectbox','stMultiSelect','stRadio','stSlider','stNumberInput','stCheckbox','stSegmentedControl'].map(k=>'[data-testid="'+k+'"]').join(',');
 const live=[...active.panel.querySelectorAll(selector)],copies=[...root.querySelectorAll(selector)];
 copies.forEach((node,i)=>{if(live[i])node.outerHTML=widgetText(live[i])});
 for(const details of root.querySelectorAll('details'))details.setAttribute('open','');
 // Include all nested tab sections, each labelled, so no related content is lost.
 for(const group of root.querySelectorAll('[role="tablist"]')){
  for(const tab of group.querySelectorAll('[role="tab"]')){const id=tab.getAttribute('aria-controls'),panel=[...root.querySelectorAll('[role="tabpanel"]')].find(p=>p.id===id);if(panel){panel.removeAttribute('hidden');panel.style.display='block';panel.insertAdjacentHTML('afterbegin','<h3 class="export-subsection">'+escape(tab.textContent.trim())+'</h3>')}}group.remove();
 }
 for(const panel of root.querySelectorAll('[role="tabpanel"]')){panel.removeAttribute('hidden');panel.style.display='block'}
 // Evaluation starts at 01 Results, as requested, and continues to its last block.
 if(active.name==='Evaluación 80 kW'){
  const marker=[...root.querySelectorAll('.valuation-section em')].find(el=>/^01\s*\//.test(el.textContent.trim()));
  const body=root.querySelector(':scope > [data-testid="stVerticalBlock"]')||root;
  if(marker){let branch=marker;while(branch.parentElement&&branch.parentElement!==body)branch=branch.parentElement;
   if(branch.parentElement===body)while(body.firstElementChild!==branch)body.firstElementChild.remove();}
 }
 for(const node of root.querySelectorAll('[data-testid="stDownloadButton"],[data-testid="stButton"],[data-testid="stPopover"],[data-testid="stElementToolbar"],button,script,iframe,[data-valuation-export],[data-testid="stIconMaterial"],svg[aria-hidden="true"]'))node.remove();
 for(const node of root.querySelectorAll('*')){
  for(const attr of [...node.attributes])if(attr.name.startsWith('on'))node.removeAttribute(attr.name);
  if(node.tagName==='A'&&/^javascript:/i.test(node.getAttribute('href')||''))node.removeAttribute('href');
 }
 if(root.querySelector('[data-testid="stDataFrame"]'))throw Error('Hay una tabla sin preparar; espera a que termine la carga e inténtalo nuevamente.');
 return {content:root.innerHTML,plots};
}
const readerCSS=`
*{box-sizing:border-box}body{margin:0;background:#f3f5f6;color:#263b49;font:14px/1.65 system-ui,sans-serif}.export-header{background:#262a2d;color:#fbfaf7;border-top:4px solid #936747;padding:30px max(24px,calc((100vw - 1440px)/2))}.export-header small{font-size:10px;letter-spacing:1.5px;color:#c8c0b4}.export-header h1{font-size:30px;line-height:1.2;letter-spacing:-.6px;margin:12px 0}.export-header p{font-size:12px;color:#c8c0b4;margin:6px 0}.export-main{max-width:1488px;margin:24px auto;padding:24px;background:#fff;border:1px solid #dce5ea;border-radius:10px}.export-main [data-testid="stHorizontalBlock"]{display:flex;gap:22px;align-items:stretch;flex-wrap:wrap}.export-main [data-testid="stColumn"]{flex:1;min-width:270px}.export-main [data-testid="stVerticalBlock"]{display:block}.export-main [data-testid="stElementContainer"]{width:100%!important;position:static!important;margin:10px 0;height:auto!important}.export-main [data-testid="stVerticalBlockBorderWrapper"]{border:1px solid #dce5ea;border-radius:8px;padding:18px;margin:16px 0}.export-main [data-testid="stCaptionContainer"]{color:#6b818e;font-size:12px}.export-main [data-testid="stMarkdownContainer"] p{margin:8px 0}.export-main h3{color:#263b49;line-height:1.35}.export-main h5{font-size:15px}.export-table{overflow:auto;width:100%;margin:18px 0}.export-table table{border-collapse:collapse;min-width:100%;font-size:12px;line-height:1.6}.export-table th{background:#edf2f5;color:#284957;text-align:left;padding:12px;white-space:normal}.export-table td{padding:11px 12px;border-bottom:1px solid #e4ebef}.export-table tbody tr:nth-child(even){background:#fafbfc}.export-plot{width:100%;min-height:330px;margin:12px 0}.export-control{border-left:3px solid #936747;background:#f8f6f2;margin:10px 0;padding:9px 13px;font-size:12px;display:flex;gap:14px;flex-wrap:wrap}.export-control b{color:#4c6070}.export-control span{color:#263b49}.export-main details{padding:12px;border:1px solid #e3e9ed;border-radius:6px;margin:12px 0}.export-main summary{font-weight:650;cursor:pointer}.export-subsection{border-bottom:2px solid #dce6ec;padding-bottom:10px;margin-top:24px}.export-footer{max-width:1488px;margin:12px auto 30px;padding:0 24px;font-size:11px;color:#6b818e}[hidden]{display:none!important}@media(max-width:700px){.export-main{margin:10px 6px;padding:14px}.export-header{padding:24px 18px}.export-header h1{font-size:25px}.export-main [data-testid="stColumn"]{min-width:100%;flex-basis:100%}.export-table table{font-size:11px}}@media print{body{background:white}.export-main{border:0;margin:0}.export-plot,.valuation-kpis{break-inside:avoid}}`;
button.onclick=async()=>{
 if(busy||!args||!ready())return;busy=true;button.disabled=true;button.textContent='Preparando HTML…';status.textContent='Preparando la pestaña activa';
 try{
  const active=activeTab();if(!active)throw Error('No se encontró una pestaña activa.');
  const {content,plots}=snapshot(active),meta=args.metadata;
  const init=`const figures=${safeJSON(plots)};Promise.all(figures.map(f=>{f.layout={...f.layout,autosize:true};delete f.layout.width;return Plotly.newPlot(f.id,f.data,f.layout,{responsive:true,displaylogo:false,scrollZoom:false});})).then(()=>{window.__exportReady=true}).catch(e=>{document.getElementById('export-error').textContent='No se pudo dibujar un gráfico: '+e.message});`;
  const page='<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+escape(active.name)+' · Ventorq Technologies</title><style>'+args.css+'\n'+readerCSS+'</style></head><body><header class="export-header"><small>VENTORQ TECHNOLOGIES / CASO DE INVERSIÓN / 80 kW</small><h1>'+escape(active.name)+'</h1><p>Escenario '+escape(meta.scenario)+' · '+escape(meta.currency)+' · TC '+escape(meta.fx)+' CLP/USD · Año de detalle '+escape(meta.year)+'</p><p>Fuente consultada: '+escape(meta.fetched)+' · Descargado '+escape(new Date().toLocaleString('es-CL',{timeZone:'America/Santiago'}))+'</p></header><main class="export-main st-key-analysis_option"><div class="st-key-option4_valuation80">'+content+'</div></main><footer class="export-footer">Contenido de la pestaña seleccionada con sus tablas completas y selecciones aplicadas. Los controles se conservan como referencia; los gráficos permiten consultar sus valores sin conexión.<div id="export-error" role="status"></div></footer><script>'+args.plotly.replace(/<\/script/gi,'<\\/script')+'</'+'script><script>'+init+'</'+'script></body></html>';
  const url=URL.createObjectURL(new Blob([page],{type:'text/html;charset=utf-8'})),anchor=document.createElement('a');anchor.href=url;anchor.download='Ventorq_80kW_'+active.name.normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/gi,'_')+'_'+meta.currency+'.html';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),3000);status.textContent='Descargado: '+active.name;
 }catch(error){status.textContent=error.message;button.title=error.message;button.textContent='Reintentar HTML';send('streamlit:setComponentValue',{value:{error:error.message},dataType:'json'});}
 finally{busy=false;if(button.textContent!=='Reintentar HTML')button.textContent='↓ Descargar vista HTML';update();}
};
send('streamlit:componentReady',{apiVersion:1});send('streamlit:setFrameHeight',{height:40});
