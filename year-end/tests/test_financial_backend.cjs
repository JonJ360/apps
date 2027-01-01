// Synthetic isolated PostgreSQL/PGlite contract tests, no production credentials.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const root=process.env.PGLITE_ROOT||'C:/Users/jonj/AppData/Local/hermes/cache/scratch/yec-financial-test/node_modules/@electric-sql/pglite';
const {PGlite}=require(root+'/dist/index.cjs');const {pgcrypto}=require(root+'/dist/contrib/pgcrypto.cjs');
let checks=0;const ok=(v,m)=>{assert.ok(v,m);checks++};
class NativeDB{constructor(){const {Client}=require(root+'/../../pg');this.client=new Client();this.ready=this.client.connect()}async exec(sql){await this.ready;return this.client.query(sql)}async query(sql,args){await this.ready;return this.client.query(sql,args)}async close(){await this.client.end()}}
const native=process.env.YEC_PG_NATIVE==='1';
(async()=>{const db=native?new NativeDB():new PGlite({extensions:{pgcrypto}});try{
await db.exec(`create role anon;create role authenticated;create role service_role bypassrls;create schema extensions;create extension pgcrypto with schema extensions;
create table public.yec_sessions(token_hash text primary key,username text,expires_at timestamptz default now()+interval '1 day');
create table public.yec_workspaces(year integer primary key,source jsonb,overrides jsonb default '{}',versions jsonb default '{}',notes jsonb default '{}');
alter default privileges in schema public grant truncate,trigger,references on tables to anon,authenticated,service_role;
insert into public.yec_workspaces(year,source,notes) values(2026,'{"years":{"2026":{"companies":[{"id":"4","name":"SYNTHETIC ONLY","cells":{"G":"done","financials_complete":"open"}}]}}}','{"4":"Preserve synthetic note"}');
insert into public.yec_sessions(token_hash,username) values(encode(extensions.digest('synthetic-owner-session','sha256'),'hex'),'JONJ'),(encode(extensions.digest('synthetic-owner-session-2','sha256'),'hex'),'JONJ'),(encode(extensions.digest('synthetic-other-session','sha256'),'hex'),'OTHER');`);
await db.exec(fs.readFileSync(path.join(__dirname,'../supabase/yearend-financial-review.sql'),'utf8'));
const q=async(sql,args=[])=>db.query(sql,args),one=async(sql,args=[])=>Object.values((await q(sql,args)).rows[0])[0];
const fail=async(fn,code)=>{try{await fn();assert.fail('Expected rejection')}catch(e){if(e.code==='ERR_ASSERTION')throw e;if(code)assert.equal(e.code,code);checks++}};
const api=(action,data={},token='synthetic-owner-session')=>one('select public.yec_financial_api($1,$2,$3)',[action,token,data]);
const hash=x=>crypto.createHash('sha256').update(x).digest('hex');
const A=hash('full-account-scope-1'),B=hash('full-account-scope-2'),C=hash('full-account-scope-3');
function doc(version,balance='10',keys=[A,B]){let accounts=keys.map(k=>({key:k,number:k===A?'001':'286',balance:k===A?balance:'20',required_task:k===B?'G':''}));return {company_id:'4',company:'SYNTHETIC ONLY',year:2026,scope:'SYNTH|all',cutoff:'2026-12-31',source_as_of:'2027-01-01',source_hash:hash(version),export_version:version,document_hash:hash(version),accounts,balance:accounts.map((a,i)=>({id:a.key,label:'Synthetic '+i,accounts:[a.key],reviewable:true,type:'account',values:{current_balance:a.balance}})).concat([{id:'aggregate',accounts:keys,reviewable:true,type:'section',label:'Synthetic aggregate',values:{current_balance:'30'}}])};}
const publish=d=>one('select public.yec_financial_publish($1)',[d]);
const snapshot=id=>api('snapshot',{company_id:'4',...(id?{document_id:id}:{})});
const review=async(s,row,reviewed=true,extra={},token)=>api('review',{company_id:'4',document_id:s.document_id,row_id:row,reviewed,expected_revision:s.revision,expected_task_version:s.task_g_version,request_id:crypto.randomUUID(),...extra},token);
const before=await one('select to_jsonb(w) from public.yec_workspaces w');
await fail(()=>api('snapshot',{},''),'28000');await fail(()=>api('snapshot',{},'synthetic-other-session'),'42501');
const d1=doc('v1'),id1=await publish(d1);let s=await snapshot();ok(s.reviews.every(r=>!r.effective_reviewed),'Historical G done must not seed review');
ok(await publish(d1)===id1,'Repeated import returns immutable ID');ok((await snapshot()).revision===s.revision,'Idempotent import does not bump revision');
s=await review(s,A);ok(s.reviews.find(r=>r.account_key===A).effective_reviewed,'Manual review stored');
const stale={...s,revision:s.revision-1};await fail(()=>review(stale,B),'40001');
await fail(()=>review(s,B),'P0001');await fail(()=>review(s,B,true,{task_key:'G',evidence:''}),'P0001');
s=await review(s,B,true,{task_key:'G',evidence:'Synthetic explicit reconciled owner allocations'});ok(s.reviews.every(r=>r.effective_reviewed),'Explicit verified task linkage only');
let id2=await publish(doc('v2'));s=await snapshot();ok(s.reviews.every(r=>r.effective_reviewed),'Unchanged account balances carry');ok(s.reviews.every(r=>r.origin_document===id1),'Original reviewed snapshot provenance retained');
const old=await snapshot(id1);ok(!old.current&&old.reviews.every(r=>r.effective_reviewed),'Old source and review retained');await fail(()=>review(old,A),'40001');
let request={company_id:'4',document_id:s.document_id,row_id:A,reviewed:false,expected_revision:s.revision,request_id:crypto.randomUUID()};
s=await api('review',request);const eventCount=s.events.length;let retry=await api('review',request);ok(retry.events.length===eventCount,'Lost-response exact retry no duplicate audit');await fail(()=>api('review',{...request,reviewed:true}),'P0001');
s=await review(s,A);let unchanged=await api('review',{...request,reviewed:true,expected_revision:s.revision,request_id:crypto.randomUUID()});ok(unchanged.events.length===s.events.length,'Accepted no-op receipt without invented event');
const staleTaskSnapshot={...s};
await q(`update public.yec_workspaces set overrides='{"4:G":"open"}',versions='{"4:G":1}' where year=2026`);ok((await snapshot(id1)).reviews.every(r=>r.effective_reviewed),'Historical reviewed snapshot remains preserved after task reopening');s=await snapshot();ok(!s.reviews.find(r=>r.account_key===B).effective_reviewed,'Task reopening invalidates linked green');
await q(`update public.yec_workspaces set overrides='{"4:G":"done"}',versions='{"4:G":2}' where year=2026`);s=await snapshot();ok(!s.reviews.find(r=>r.account_key===B).effective_reviewed,'Re-done task cannot revive old proof');
await fail(()=>review(staleTaskSnapshot,B,true,{task_key:'G',expected_task_version:0,evidence:'Synthetic stale pre-reopen evidence'}),'40001');
s=await review(s,B,true,{task_key:'G',evidence:'Synthetic renewed owner allocation review'});
await publish(doc('v3','11'));s=await snapshot();ok(!s.reviews.find(r=>r.account_key===A).effective_reviewed,'Changed balance unreviewed');ok((await snapshot(id2)).reviews.find(r=>r.account_key===A).reviewed,'Previous reviewed amount preserved');
await publish(doc('v4','11',[A,C]));s=await snapshot();ok(!s.reviews.find(r=>r.account_key===C).effective_reviewed,'Added/split account unreviewed');ok(!s.reviews.some(r=>r.account_key===B),'Removed account not carried');
await publish(doc('v5','11',[A,B,C]));s=await snapshot();ok(!s.reviews.find(r=>r.account_key===B).effective_reviewed,'Removed then re-added account is not auto reviewed');
let first=await review(s,A,true,{},'synthetic-owner-session-2');await fail(()=>review(s,C,true,{},'synthetic-owner-session'),'40001');ok(first.reviews.find(r=>r.account_key===A).actor==='JONJ','Second session uses server identity');
await fail(()=>q('update public.yec_financial_documents set payload=payload'),'P0001');await fail(()=>q('delete from public.yec_financial_events'),'P0001');
for(const role of ['anon','authenticated','service_role']){await db.exec('set role '+role);await fail(()=>q('select * from public.yec_financial_documents'),'42501');await fail(()=>q('truncate public.yec_financial_events'),'42501');await fail(()=>q("select public.yec_financial_publish('{}')"),'42501');await db.exec('reset role');}
if(native){
 const {Client}=require(root+'/../../pg');const c1=new Client({application_name:'yec_financial_race_holder'}),c2=new Client({application_name:'yec_financial_race_waiter'});await c1.connect();await c2.connect();
 try{
  await c1.query('set role anon');await c2.query('set role anon');
  let live=await snapshot();const req={company_id:'4',document_id:live.document_id,row_id:C,reviewed:true,expected_revision:live.revision,request_id:crypto.randomUUID()};
  await c1.query('begin');const accepted=await c1.query('select public.yec_financial_api($1,$2,$3) as value',['review','synthetic-owner-session',req]);
  const waiting=c2.query('select public.yec_financial_api($1,$2,$3) as value',['review','synthetic-owner-session-2',{...req,request_id:crypto.randomUUID()}]).then(x=>({ok:true,x}),e=>({ok:false,code:e.code}));
  let observed=false;for(let i=0;i<50;i++){const r=await q("select wait_event_type from pg_stat_activity where application_name='yec_financial_race_waiter'");if(r.rows[0]?.wait_event_type==='Lock'){observed=true;break}await new Promise(r=>setTimeout(r,30))}ok(observed,'Independent session actually blocked on database lock');
  await c1.query('commit');const loser=await waiting;ok(!loser.ok&&loser.code==='40001','Concurrent stale session rejected after winner commits');
  const again=await c2.query('select public.yec_financial_api($1,$2,$3) as value',['review','synthetic-owner-session-2',req]);ok(again.rows[0].value.events.length===accepted.rows[0].value.events.length,'Concurrent exact request retry deduplicates across sessions');
  await c1.query('reset role');await c2.query('reset role');
  live=await snapshot();await c1.query('begin');await c1.query('select public.yec_financial_publish($1)',[doc('v6','12',[A,B,C])]);
  const importRace=c2.query('select public.yec_financial_api($1,$2,$3)',['review','synthetic-owner-session',{company_id:'4',document_id:live.document_id,row_id:A,reviewed:true,expected_revision:live.revision,request_id:crypto.randomUUID()}]).then(()=>({ok:true}),e=>({ok:false,code:e.code}));
  observed=false;for(let i=0;i<50;i++){const r=await q("select wait_event_type from pg_stat_activity where application_name='yec_financial_race_waiter'");if(r.rows[0]?.wait_event_type==='Lock'){observed=true;break}await new Promise(r=>setTimeout(r,30))}ok(observed,'Review waits behind actual source publication');await c1.query('commit');const publishLoser=await importRace;ok(!publishLoser.ok&&publishLoser.code==='40001','Source publication prevents stale review');
  live=await snapshot();await c1.query('begin');await c1.query(`update public.yec_workspaces set overrides='{"4:G":"open"}',versions='{"4:G":3}' where year=2026`);
  const reopenRace=c2.query('select public.yec_financial_api($1,$2,$3)',['review','synthetic-owner-session',{company_id:'4',document_id:live.document_id,row_id:B,reviewed:true,task_key:'G',evidence:'Synthetic reviewed source support',expected_revision:live.revision,expected_task_version:live.task_g_version,request_id:crypto.randomUUID()}]).then(()=>({ok:true}),e=>({ok:false,code:e.code}));
  observed=false;for(let i=0;i<50;i++){const r=await q("select wait_event_type from pg_stat_activity where application_name='yec_financial_race_waiter'");if(r.rows[0]?.wait_event_type==='Lock'){observed=true;break}await new Promise(r=>setTimeout(r,30))}ok(observed,'Task-linked review waits behind task reopening');await c1.query('commit');const taskLoser=await reopenRace;ok(!taskLoser.ok&&taskLoser.code==='40001','Reopened task cannot acquire a green during race');
 }finally{await c1.query('rollback').catch(()=>{});await c2.query('rollback').catch(()=>{});await c1.end();await c2.end()}
}
await q(`update public.yec_workspaces set overrides='{}',versions='{}' where year=2026`);ok(JSON.stringify(await one('select to_jsonb(w) from public.yec_workspaces w'))===JSON.stringify(before),'Notes/source/checklist restored and untouched by feature');
console.log(JSON.stringify({passed:checks,engine:native?'isolated native PostgreSQL17.12':'isolated PGlite real PostgreSQL with pgcrypto',concurrency:native?'independent sessions; observed lock waits; review/CAS,publication/review,task-reopen races':'two tokens, serialized stale-CAS; true multi-session test separate'}));
}finally{await db.close()}})().catch(e=>{console.error(e.message,e.code,e.where||'');process.exit(1)});
