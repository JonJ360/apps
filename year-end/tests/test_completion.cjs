'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const ctx=vm.createContext({});vm.runInContext(fs.readFileSync(__dirname+'/../render.js.part','utf8'),ctx);
assert.equal(typeof ctx.completion,'function','Completion calculation must exist');
const rows=[{cells:{a:'done',b:'na'}},{cells:{a:'in_progress',b:'done'}},{cells:{a:'open',b:'na'}}];
ctx.rows=rows;ctx.columns=[{key:'a'},{key:'b'}];ctx.effective=(r,k)=>r.cells[k];
function result(expr){return JSON.parse(JSON.stringify(vm.runInContext(expr,ctx)))}
assert.deepEqual(result('completion(rows,columns,effective)'),{done:2,applicable:4,percent:50});
assert.deepEqual(result('completion(rows,[columns[0]],effective)'),{done:1,applicable:3,percent:33});
assert.deepEqual(result('completion(rows,[columns[1]],effective)'),{done:1,applicable:1,percent:100});
assert.deepEqual(result('completion([],columns,effective)'),{done:0,applicable:0,percent:null});
ctx.rows=[{cells:{a:'na',b:'na'}}];assert.equal(result('completion(rows,columns,effective)').percent,null);
ctx.rows=[{cells:{a:'done'}},{cells:{a:'open'}}];ctx.effective=(r,k)=>'done';assert.equal(result('completion(rows,[columns[0]],effective)').percent,100);
ctx.rows=Array.from({length:201},(_,i)=>({cells:{a:i?'done':'open'}}));ctx.effective=(r,k)=>r.cells[k];assert.equal(result('completion(rows,[columns[0]],effective)').percent,99);
console.log('PASS: effective overrides, weighted cells, N/A excluded, orange/open zero, all N/A, empty, floor rounding never false 100.');
