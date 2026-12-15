const test=require('node:test'),assert=require('node:assert/strict');
const {dispatch,interpolate}=require('../simulation_v2/assets/energy_flow.js');
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-9,`${a} != ${b}`);
test('dispatch conserves AC power, storage losses, capacity and converter limits over a day',()=>{
 const generation=Array.from({length:96},(_,i)=>40+40*Math.sin(i/8));
 const rows=dispatch(generation,Array(96).fill(35),{capacity:120,pcs:20,initial:.5});
 assert.ok(rows.some(r=>r.charge>0));assert.ok(rows.some(r=>r.discharge>0));
 for(const r of rows){close(r.wind+r.discharge+r.imported,r.load+r.charge+r.exported);close(r.stored-r.before,(r.charge*Math.sqrt(.9)-r.discharge/Math.sqrt(.9))*.25);assert.ok(r.soc>=10-1e-9&&r.soc<=95+1e-9);assert.ok(r.charge<=20&&r.discharge<=20);assert.equal(r.charge*r.discharge,0);assert.equal(r.imported*r.exported,0);}
});
test('no battery routes surplus to grid and deficit from grid',()=>{const rows=dispatch([80,0],[30,30],{capacity:0,pcs:40,initial:.5});close(rows[0].exported,50);close(rows[1].imported,30);for(const r of rows){assert.equal(r.soc,null);assert.equal(r.charge,0);assert.equal(r.discharge,0);}});
test('full and empty limits and disabled PCS do not create energy',()=>{const full=dispatch([80],[0],{capacity:100,pcs:100,initial:.95})[0];close(full.charge,0);close(full.exported,80);const empty=dispatch([0],[80],{capacity:100,pcs:100,initial:.1})[0];close(empty.discharge,0);close(empty.imported,80);const disabled=dispatch([0],[80],{capacity:100,pcs:0,initial:.9})[0];close(disabled.discharge,0);close(disabled.stored,90);});
test('interpolation uses selected curve and never extrapolates',()=>{close(interpolate([4,6,8],[0,20,60],5),10);close(interpolate([4,6,8],[0,20,60],8),60);close(interpolate([4,6,8],[0,20,60],9),0);});
