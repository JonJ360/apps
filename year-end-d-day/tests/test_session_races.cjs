'use strict';
// Synthetic deferred transport only. No network or real credentials.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const fullSource=fs.readFileSync(path.join(__dirname,'../runtime.js.part'),'utf8');
const source=fullSource.split('// APPROVED_RENDER')[0]+'\n'+fullSource.split('\n').find(line=>line.includes("$('logout').onclick="));
function setup(){
 const nodes=new Map(),storage=new Map(),requests=[];
 const node=id=>{if(!nodes.has(id))nodes.set(id,{value:'synthetic',hidden:true,disabled:false,open:false,textContent:'',classList:{add(){},remove(){}},replaceChildren(){},showModal(){this.open=true},close(){this.open=false}});return nodes.get(id)};
 const store={getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)};
 const c=vm.createContext({document:{getElementById:node,querySelector:node,body:node('body')},localStorage:store,sessionStorage:store,AbortController,crypto:require('node:crypto'),setTimeout,clearTimeout,fetch:(url,options)=>new Promise((resolve,reject)=>requests.push({body:JSON.parse(options.body),resolve,reject}))});
 vm.runInContext(source+'\nlet applied=0;apply=()=>{applied++;state={user:token}};',c);
 const run=s=>vm.runInContext(s,c),reply=(i,status,data)=>requests[i].resolve({ok:status<400,status,json:async()=>data});
 return {run,reply,requests,node,storage};
}
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 let count=0;
 for(const replacement of ['', 'replacement']){
  // Login response cannot install a token after logout or replacement.
  let t=setup(),p=t.run("authenticate('login')");
  t.run(`token=${JSON.stringify(replacement)};gate(false)`);
  t.reply(0,200,{token:'stale'});await p;
  assert.equal(t.run('token'),replacement);assert.equal(t.run('applied'),0);assert.equal(t.requests.length,1);count++;
  // Already-issued login snapshot cannot expose private data after transition.
  t=setup();p=t.run("authenticate('login')");t.reply(0,200,{token:'issued'});await tick();
  assert.equal(t.requests[1].body.p_token,'issued');
  t.run(`token=${JSON.stringify(replacement)};gate(false)`);
  t.reply(1,200,{private:'stale'});await p;
  assert.equal(t.run('applied'),0);assert.equal(t.run('token'),replacement);count++;
 }
 for(const status of [401,403]){
  const t=setup();t.run("token='old'");const p=t.run("api('snapshot').catch(e=>e.status)");
  t.run("token='new';gate(false);state={user:'new'}");const generation=t.run('epoch');t.reply(0,status,{message:'expired'});
  assert.equal(await p,status);assert.equal(t.run('token'),'new');assert.equal(t.run('epoch'),generation);assert.equal(t.run('state.user'),'new');count++;
 }
 // Stale catch/finally cannot clear identity, display error, or enable a newer login.
 const t=setup(),old=t.run("authenticate('login')");t.run("gate();");const newer=t.run("authenticate('login')");
 t.requests[0].reject(Error('stale failure'));await old;
 assert.equal(t.node('authError').hidden,true);assert.equal(t.node('signIn').disabled,true);
 t.reply(1,200,{token:'current'});await tick();t.reply(2,200,{});await newer;
 assert.equal(t.run('applied'),1);assert.equal(t.run('token'),'current');assert.equal(t.node('signIn').disabled,false);count++;
 for(const failure of [true,false]){
  const x=setup();x.run("token='old'");const oldRefresh=x.run('refresh()');
  x.run("token='replacement';gate(false)");const newRefresh=x.run('refresh()');
  if(failure)x.requests[0].reject(Error('old refresh'));else x.reply(0,200,{});
  await oldRefresh;assert.equal(x.run('loading'),true);assert.equal(x.run('applied'),0);assert.equal(x.node('message').hidden,true);assert.equal(x.node('authError').hidden,true);
  x.reply(1,200,{});await newRefresh;assert.equal(x.run('loading'),false);assert.equal(x.run('applied'),1);count++;
 }
 {
  const x=setup();x.run("token='old'");const oldRefresh=x.run('refresh()');const login=x.run("authenticate('login')");
  x.requests[0].reject(Error('obsolete'));await oldRefresh;assert.equal(x.node('authError').hidden,true);assert.equal(x.node('signIn').disabled,true);
  x.reply(1,200,{token:'new'});await tick();x.reply(2,200,{});await login;assert.equal(x.run('applied'),1);count++;
 }
 {
  const x=setup();x.run("token='old'");const logout=x.node('logout').onclick();x.run("token='new';gate(false);state={user:'new'}");x.node('accountDialog').open=true;
  x.reply(0,200,{});await logout;assert.equal(x.run('token'),'new');assert.equal(x.run('state.user'),'new');assert.equal(x.node('accountDialog').open,true);count++;
 }
 {
  const x=setup();x.run("token='old';state={versions:{}};function render(){}");const oldSave=x.run("mutate('set','r','c','done')");
  x.run("token='new';gate(false);state={versions:{}}");const newSave=x.run("mutate('set','r','c','done')");
  x.reply(0,200,{});await oldSave;assert.equal(x.run("pending.has('r:c')"),true);assert.equal(x.run('applied'),0);
  x.reply(1,200,{});await newSave;assert.equal(x.run("pending.has('r:c')"),false);count++;
 }
 console.log(`PASS ${count} session-race cases; synthetic Node VM transport only`);
})().catch(e=>{console.error(e);process.exitCode=1});
