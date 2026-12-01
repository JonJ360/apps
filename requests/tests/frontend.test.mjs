import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const load=()=>require('../app.js');
test('native email handoff contains only canonical task ID, never link or message contents',()=>{
 const {composeURI}=load();const id='ba0e04f9-d82c-4694-a5e8-a2357ad60586';assert.equal(new URL(composeURI(id),'https://jonj360.github.io/apps/requests/').protocol,'requests360:','Browser must recognize a native protocol, not resolve a GitHub Pages path');assert.equal(composeURI(id),'requests360://compose/'+id);
 for(const bad of [null,'','../escape',id+'?token=private',id+'#private',id+'\n'])assert.throws(()=>composeURI(bad));
});
test('recipient links are canonical, stable and reject malformed capabilities',()=>{
 const {recipientLink}=load();const token='a'.repeat(64);
 assert.equal(recipientLink(token),'https://jonj360.github.io/apps/requests/#task='+token);
 assert.equal(recipientLink(token),recipientLink(token));
 for(const invalid of ['bad',token+'&x=1','',null])assert.throws(()=>recipientLink(invalid));
});
test('batch partitions are disjoint and Submitted stays Active until explicit close',()=>{
 const {requestsInBatch}=load();const rows=['open','in_progress','needs_clarification','submitted','closed'].map(status=>({status}));
 assert.deepEqual(requestsInBatch(rows,'active').map(r=>r.status),['open','in_progress','needs_clarification','submitted']);
 assert.deepEqual(requestsInBatch(rows,'closed').map(r=>r.status),['closed']);
 assert.deepEqual(requestsInBatch(rows,'active','submitted').map(r=>r.status),['submitted']);
 assert.equal(requestsInBatch(rows,'closed','submitted').length,1);
 assert.deepEqual(rows.map(r=>r.status),['open','in_progress','needs_clarification','submitted','closed']);
});
test('create payload parses quoted TSV/CSV and separates response columns',()=>{
 const {createPayload}=load();
 const p=createPayload({title:'Review',recipient:'Recipient',instructions:'Please review',source:'Account,Description\n001,"one, two"\n002,three',fields:'Response\nNext action',expires:''});
 assert.equal(p.rows[0].cells.source_1,'001');
 assert.equal(p.rows[0].cells.source_2,'one, two');
 assert.equal(p.columns.filter(c=>c.editable).length,2);
 assert.equal(p.columns[2].type,'textarea');
 assert.throws(()=>createPayload({title:'',source:'x\ny',fields:'Answer'}));
 assert.throws(()=>createPayload({title:'x',source:'x\ny,z',fields:'Answer'}));
 assert.throws(()=>createPayload({title:'x',source:'x\ny',fields:'Answer\nAnswer'}));
 assert.throws(()=>createPayload({title:'x',source:'x\ny',fields:'Answer',expires:'bad'}));
});
test('save coordinator serializes edits, flushes debounce before submit and uses fresh CAS version',async()=>{
 const {createSaver}=load();let release;const calls=[];
 const save=createSaver({version:3,answers:{r:{a:'old'}}},async p=>{calls.push(p);if(calls.length===1)await new Promise(r=>release=r);return {version:p.p_version+1,status:p.p_submit?'submitted':'open'};},()=>{},10000);
 save.edit('r','a','first');const pending=save.flush();
 await new Promise(r=>setImmediate(r));save.edit('r','a','latest');const submit=save.submit();release();await Promise.all([pending,submit]);
 assert.deepEqual(calls.map(p=>[p.p_version,p.p_submit,p.p_answers.r.a]),[[3,false,'first'],[4,true,'latest']]);
 assert.equal(save.dirty,false);assert.throws(()=>save.edit('r','a','after submit'));
});
test('CAS failure blocks subsequent writes and preserves unsaved answers',async()=>{
 const {createSaver}=load();let calls=0;
 const save=createSaver({version:1,answers:{}},async()=>{calls++;throw {code:'40001',message:'contains secret'};},()=>{},10000);
 save.edit('r','a','draft');await assert.rejects(save.flush());
 await assert.rejects(save.submit());assert.equal(calls,1);assert.equal(save.answers.r.a,'draft');assert.equal(save.dirty,true);
});
test('uploads validate types and reserve, upload without overwrite, finish in order',async()=>{
 const {uploadFile,validateFile,isOwner}=load();const events=[];
 const file={name:'evidence.pdf',size:20,type:'application/pdf',arrayBuffer:async()=>new ArrayBuffer(20)};
 assert.equal(validateFile(file),true);
 for(const f of [{name:'bad.html',size:2,type:'text/html'},{name:'x.exe',size:2,type:'application/pdf'},{...file,size:10485761}])assert.throws(()=>validateFile(f));
 const client={rpc:async(name,p)=>{events.push(name);return {data:name.includes('reserve')?{id:'f',path:'safe/path'}:{id:'f',status:'ready'}};},storage:{from:bucket=>({upload:async(path,f,opts)=>{assert.equal(bucket,'request-files');assert.equal(path,'safe/path');assert.equal(opts.upsert,false);events.push('upload');return {data:{}};}})}};
 await uploadFile(client,'token','row',file);
 assert.deepEqual(events,['req_public_reserve_file','upload','req_public_finish_file']);
 assert.equal(isOwner({user:{id:'b605d98f-498e-4a94-94cf-e055ed2b5fcc'}}),true);
 assert.equal(isOwner({user:{id:'other',email:'jon@example.com'}}),false);
});
test('document provides private local assets, accessible shell and no external fonts',async()=>{
 const {readFile}=await import('node:fs/promises');const html=await readFile(new URL('../index.html',import.meta.url),'utf8');
 assert.match(html,/name="referrer" content="no-referrer"/);
 assert.match(html,/id="app"/);assert.match(html,/aria-live="polite"/);
 assert.match(html,/\.\.\/vendor\/supabase.min.js/);assert.match(html,/\.\.\/shared-session.js/);
 assert.doesNotMatch(html,/fonts.googleapis|analytics|localStorage/);
 assert.equal(typeof load().boot,'function');
});
test('failed upload never finishes and redacts thrown backend errors',async()=>{
 const {uploadFile}=load();const calls=[];const client={rpc:async name=>{calls.push(name);return {data:{id:'id',path:'path'}};},storage:{from:()=>({upload:async()=>{throw Error('RAW_SECRET_TOKEN');}})}};
 await assert.rejects(uploadFile(client,'secret','row',{name:'a.pdf',size:1,type:'application/pdf',arrayBuffer:async()=>new ArrayBuffer(1)}),error=>!error.message.includes('RAW_SECRET_TOKEN')&&/pending|confirmed/i.test(error.message));
 assert.deepEqual(calls,['req_public_reserve_file','req_public_cancel_file']);
});
test('uploads raw bytes to keep Storage reservation size exact',async()=>{
 const {uploadFile}=load();let uploaded;const bytes=new ArrayBuffer(8);const client={rpc:async(name)=>({data:name==='req_public_reserve_file'?{id:'id',path:'path'}:{id:'id',status:'ready'}}),storage:{from:()=>({upload:async(path,body,opts)=>{uploaded={body,opts};return {data:{path}};}})}};
 await uploadFile(client,'token','row',{name:'a.pdf',size:8,type:'application/pdf',arrayBuffer:async()=>bytes});assert.equal(uploaded.body,bytes);assert.equal(uploaded.opts.upsert,false);
});
test('autosave debounce coalesces rapid input',async()=>{
 const {createSaver}=load();const sent=[];const s=createSaver({version:1,answers:{}},async p=>{sent.push(p);return {version:2};},()=>{},10);
 s.edit('r','k','a');s.edit('r','k','ab');await new Promise(r=>setTimeout(r,35));assert.equal(sent.length,1);assert.equal(sent[0].p_answers.r.k,'ab');
});
test('attachment recovery flushes dirty/inflight saves before either refresh and preserves drafts on failure',async()=>{
 const {createSaver,refreshAfterSave}=load();
 for(const actionName of ['finish','cancel']){
  let release;const gate=new Promise(r=>release=r),events=[];const saver=createSaver({version:1,answers:{}},async payload=>{events.push('save');await gate;return {version:2};},()=>{},100000);
  saver.edit('r','work','Important unsaved research');const inflight=saver.flush();const recovering=refreshAfterSave(saver,async()=>{events.push(actionName);return true;},async()=>{events.push('read');return {answers:saver.answers};},value=>{events.push('render');assert.equal(value.answers.r.work,'Important unsaved research');});
  await new Promise(r=>setImmediate(r));assert.deepEqual(events,['save']);release();await inflight;await recovering;assert.deepEqual(events,['save',actionName,'read','render']);
  const failing=createSaver({version:1,answers:{}},async()=>{throw Error('conflict');},()=>{},100000);failing.edit('r','work','Keep this draft');let touched=false;
  await assert.rejects(refreshAfterSave(failing,async()=>{touched=true;},async()=>{touched=true;},()=>{touched=true;}));assert.equal(touched,false);assert.equal(failing.answers.r.work,'Keep this draft');
 }
});
test('token accepts exactly one 256-bit hex fragment without decoding or query fallback',()=>{
 const {tokenFromHash}=load();
 assert.equal(tokenFromHash('#task='+'a'.repeat(64)),'a'.repeat(64));
 for(const h of ['', '#task=bad','#task='+'a'.repeat(64)+'&x=1','#task=%61'.repeat(64)]) assert.equal(tokenFromHash(h),null);
});
