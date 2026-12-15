// Six funded tranches mapped onto original execution dates; execution never moves.
const releasePlan=D.releasePlan||{transfers:[],count:0},releaseMap=new Map(releasePlan.transfers.flatMap(t=>t.dates.map(date=>[date,t.releaseDate])));
function releaseDateFor(date){return releaseMap.get(date)||null}
function syncReleaseControls(){
 for(const id of ['periodic','cumulative','release']){const active=id==='release'?release:id==='cumulative'?cumulative&&!release:!cumulative&&!release;$(id).classList.toggle('active',active);$(id).setAttribute('aria-pressed',String(active));}
 for(const id of ['monthly','weekly']){$(id).disabled=release;$(id).title=release?'La liberación se organiza en '+releasePlan.count+' transferencias.':'Agrupar ejecución por '+(id==='monthly'?'mes':'semana');}
 $('release-panel').hidden=!release;
}
function releaseScopeBase(tranche){return sum(D.weekly.filter(r=>!reserve(r.category)&&tranche.dates.includes(r.date)&&(!focus||focus===r.category||reserve(focus))))}
function renderReleasePanel(){
 if(!release)return;
 $('release-method').textContent=releasePlan.count+' aportes de capital · primero el 21 de diciembre de 2026, junto con el inicio reprogramado de ejecución. Los demás aportes anticipan el gasto de cada tramo. Agrupación de semanas consecutivas que equilibra importes y penaliza adelantos de caja prolongados. No desplaza la ejecución ni añade inversión.';
 let running=0;const full=releasePlan.transfers.reduce((v,t)=>v+releaseScopeBase(t)*(1+activeRate()),0);
 $('release-body').innerHTML=releasePlan.transfers.map(t=>{const base=releaseScopeBase(t),total=base*(1+activeRate());running+=total;
 return '<tr class="'+(period===t.releaseDate?'release-selected':'')+'"><td><button class="release-select" data-release-date="'+t.releaseDate+'">'+String(t.id).padStart(2,'0')+' · Transferencia</button></td><td><strong>'+when(t.releaseDate)+'</strong></td><td>'+when(t.executionStart)+' → '+when(t.executionEnd)+'<small>'+t.periods+' períodos · '+esc(t.primaryCategory)+'</small></td><td class="num">'+money(base)+'</td><td class="num">'+money(base*activeRate())+'</td><td class="num"><strong>'+money(total)+'</strong><small>'+percent(full?total/full*100:0)+' del capital</small></td><td class="num">'+money(running)+'</td></tr>';
 }).join('');
 $('release-note').textContent=releasePlan.method+' Si la categoría está enfocada, se muestra su participación en las mismas cinco transferencias. Son fechas propuestas, no transferencias ejecutadas ni compromisos bancarios.';
}
function exportReleases(){const q=v=>'"'+String(v??'').replaceAll('"','""')+'"',header=['Aporte de capital','Ingreso propuesto','Inicio ejecución','Fin ejecución','Base USD','Contingencia USD','Total USD'],rows=releasePlan.transfers.map(t=>{const base=releaseScopeBase(t);return[t.id,t.releaseDate,t.executionStart,t.executionEnd,num(base),num(base*activeRate()),num(base*(1+activeRate()))]});const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+[header,...rows].map(r=>r.map(q).join(';')).join('\r\n')],{type:'text/csv;charset=utf-8'}));a.download='liberacion_fondos_'+(D.capacity_kw==='both'?'80_30':D.capacity_kw)+'kw_cinco_transferencias.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
$('release').onclick=()=>{release=true;cumulative=false;period=null;draw()};
$('release-csv').onclick=exportReleases;
$('release-body').onclick=e=>{const button=e.target.closest('[data-release-date]');if(button){period=period===button.dataset.releaseDate?null:button.dataset.releaseDate;draw()}};
