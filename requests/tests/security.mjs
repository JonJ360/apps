import {PGlite} from '@electric-sql/pglite';
import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const db=new PGlite();
await db.exec(`create role anon; create role authenticated; create role service_role bypassrls; create role asset_document_operator; create schema auth; create schema storage;
create function auth.uid() returns uuid language sql stable as $$select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid$$;
grant usage on schema auth to anon,authenticated;
create table storage.buckets(id text primary key,name text,public boolean,file_size_limit bigint,allowed_mime_types text[]);
create table storage.objects(id uuid default gen_random_uuid(),bucket_id text,name text,metadata jsonb);
alter table storage.objects enable row level security; grant usage on schema storage to anon,authenticated,asset_document_operator;
grant select,insert,update,delete on storage.objects to anon,authenticated,asset_document_operator;
create policy unrelated_bucket on storage.objects to asset_document_operator using(bucket_id='asset-documents') with check(bucket_id='asset-documents');
alter default privileges in schema public grant truncate,references,trigger,maintain on tables to anon,authenticated,service_role;
create table unrelated_canary(id int);`);
const before=(await db.query(`select defaclacl::text from pg_default_acl order by oid`)).rows;
const sql=await readFile(new URL('../supabase/requests.sql',import.meta.url),'utf8').catch(()=>'');
assert.ok(sql.length>100,'Requests migration not implemented');
await db.exec(sql);
const owner='b605d98f-498e-4a94-94cf-e055ed2b5fcc';
async function identity(uid='',role='anon'){await db.exec(`reset role;select set_config('request.jwt.claim.sub','${uid}',false);set role ${role}`);}
async function rpc(name,args=[]){return (await db.query(`select public.${name}(${args.map((_,i)=>'$'+(i+1)).join(',')}) as value`,args)).rows[0].value;}
let passed=0;async function check(name,fn){await fn();console.log('PASS',name);passed++;}
const payload={title:'Fixture request',recipient:'Fixture only',instructions:'Research',columns:[{key:'vendor',label:'Vendor',editable:false,type:'text'},{key:'work',label:'Work',editable:true,type:'textarea'}],rows:[{id:'r1',cells:{vendor:'Fixture A'}},{id:'r2',cells:{vendor:'Fixture B'}}]};
await check('anonymous cannot create owner requests',async()=>{await identity();await assert.rejects(()=>rpc('req_owner',['create',null,payload]),/owner|denied/i);});
await identity(owner,'authenticated');
let first=await rpc('req_owner',['create',null,payload]),id=first.request.id,token=first.token;
await check('owner create returns strong token without storing raw token',async()=>{assert.match(token,/^[a-f0-9]{64}$/);assert.equal(first.request.rows.length,2);await db.exec('reset role');let r=(await db.query('select token_hash from public.req_tasks where id=$1',[id])).rows[0];assert.notEqual(r.token_hash,token);});
await check('wrong and absent tokens cannot read',async()=>{await identity();for(const t of ['',null,'0'.repeat(64)])await assert.rejects(()=>rpc('req_public_read',[t]),/unavailable|invalid/i);});
await check('anonymous direct table read and inherited truncate denied',async()=>{for(const role of ['anon','authenticated','service_role']){await identity('',role);await assert.rejects(()=>db.query('select * from public.req_tasks'),/permission denied/);await assert.rejects(()=>db.query('truncate public.req_events'),/permission denied/);}});
let current;
await check('valid task read and answer save',async()=>{await identity();current=await rpc('req_public_read',[token]);current=await rpc('req_public_save',[token,{r1:{work:'Brake repairs'}},current.version,false]);assert.equal(current.answers.r1.work,'Brake repairs');assert.equal(current.status,'in_progress');});
await check('CAS rejects stale saves and source edits',async()=>{await assert.rejects(()=>rpc('req_public_save',[token,{},1,false]),/changed|version|conflict/i);await assert.rejects(()=>rpc('req_public_save',[token,{r1:{vendor:'changed'}},current.version,false]),/answer|column|field/i);await assert.rejects(()=>rpc('req_public_save',[token,{other:{work:'bad'}},current.version,false]),/row/i);});
let second;
await check('tokens cannot access other tasks',async()=>{await identity(owner,'authenticated');second=await rpc('req_owner',['create',null,{...payload,title:'Second fixture'}]);await identity();await assert.rejects(()=>rpc('req_public_reserve_file',[token,'other','invoice.pdf',32,'application/pdf']),/row/i);assert.notEqual((await rpc('req_public_read',[token])).id,second.request.id);});
let file;
await check('attachment reservation, token-scoped immutable storage, ready verification',async()=>{file=await rpc('req_public_reserve_file',[token,'r1','invoice.pdf',32,'application/pdf']);await db.exec(`select set_config('request.headers','${JSON.stringify({'x-request-token':token})}',false)`);await db.query('insert into storage.objects(bucket_id,name,metadata) values($1,$2,$3)',['request-files',file.path,{size:32,mimetype:'application/pdf'}]);const ready=await rpc('req_public_finish_file',[token,file.id]);assert.equal(ready.status,'ready');await db.query('update storage.objects set name=$1 where name=$2',['oops',file.path]);assert.equal((await db.query('select count(*)::int n from storage.objects where name=$1',[file.path])).rows[0].n,1);await db.exec(`select set_config('request.headers','{}',false)`);assert.equal((await db.query('select count(*)::int n from storage.objects')).rows[0].n,0);});
await check('bad attachment types and oversized files rejected',async()=>{await assert.rejects(()=>rpc('req_public_reserve_file',[token,'r1','bad.html',32,'text/html']),/file|type/i);await assert.rejects(()=>rpc('req_public_reserve_file',[token,'r1','huge.pdf',20000000,'application/pdf']),/file|size/i);});
await check('submit locks writes; owner can reopen, rotate revokes old link',async()=>{current=await rpc('req_public_read',[token]);current=await rpc('req_public_save',[token,current.answers,current.version,true]);assert.equal(current.status,'submitted');await assert.rejects(()=>rpc('req_public_save',[token,{},current.version,false]),/locked|submitted/i);await identity(owner,'authenticated');await rpc('req_owner',['reopen',id,{}]);const rotated=await rpc('req_owner',['rotate',id,{}]);await identity();await assert.rejects(()=>rpc('req_public_read',[token]),/unavailable/i);token=rotated.token;assert.equal((await rpc('req_public_read',[token])).id,id);});
await check('closed tasks readonly; expired links fail',async()=>{await identity(owner,'authenticated');await rpc('req_owner',['close',id,{}]);await identity();let r=await rpc('req_public_read',[token]);assert.equal(r.status,'closed');await assert.rejects(()=>rpc('req_public_save',[token,{},r.version,false]),/locked/i);await db.exec('reset role');await db.query("update public.req_tasks set expires_at=now()-interval '1 second' where id=$1",[id]);await identity();await assert.rejects(()=>rpc('req_public_read',[token]),/unavailable/i);});
await check('other existing storage roles unaffected and global ACLs unchanged',async()=>{await identity('','asset_document_operator');await db.query("insert into storage.objects(bucket_id,name) values('asset-documents','canary')");assert.equal((await db.query('select count(*)::int n from storage.objects')).rows[0].n,1);await db.exec('reset role');assert.deepEqual((await db.query('select defaclacl::text from pg_default_acl order by oid')).rows,before);});
await check('pending upload blocks submit; expired empty reservations reclaim capacity',async()=>{
 await identity();const t=second.token;let r=await rpc('req_public_read',[t]);const pending=await rpc('req_public_reserve_file',[t,'r1','pending.pdf',32,'application/pdf']);
 await assert.rejects(()=>rpc('req_public_save',[t,{},r.version,true]),/upload|pending/i);
 await db.exec('reset role');await db.query("update public.req_attachments set created_at=now()-interval '16 minutes' where id=$1",[pending.id]);
 await identity();await rpc('req_public_save',[t,{},r.version,true]);
 await identity(owner,'authenticated');await rpc('req_owner',['reopen',r.id,{}]);await identity();
 const fresh=await rpc('req_public_reserve_file',[t,'r1','fresh.pdf',32,'application/pdf']);assert.ok(fresh.id);
 await db.exec(`select set_config('request.headers','${JSON.stringify({'x-request-token':t})}',false)`);
 await assert.rejects(()=>db.query('insert into storage.objects(bucket_id,name,metadata) values($1,$2,$3)',['request-files',fresh.path,{size:10485760,mimetype:'application/pdf'}]),/row-level security/);
});
await db.exec('reset role');await db.exec(await readFile(new URL('../supabase/notifications.sql',import.meta.url),'utf8'));
await check('notification capability denies table access and wrong token',async()=>{await identity();await assert.rejects(()=>rpc('req_notifications',['0'.repeat(64),'list']),/denied/i);for(const table of ['req_notification_keys','req_notification_sent'])await assert.rejects(()=>db.query('select * from public.'+table),/permission denied/);});
await db.exec('reset role');const dispatchToken='e'.repeat(64);await db.query("insert into public.req_notification_keys(name,token_hash) values('dispatcher',encode(sha256(convert_to($1,'UTF8')),'hex'))",[dispatchToken]);
await check('notification summaries omit answers, validate receipts and acknowledge once',async()=>{await identity();const events=await rpc('req_notifications',[dispatchToken,'list']);assert.ok(events.length>0);assert.ok(events.every(e=>!('snapshot' in e)&&!('answers' in e)&&!('token_hash' in e)));await assert.rejects(()=>rpc('req_notifications',[dispatchToken,'ack',events[0].id,{message_id:'bad'}]),/receipt/);await rpc('req_notifications',[dispatchToken,'ack',events[0].id,{message_id:'123'}]);await rpc('req_notifications',[dispatchToken,'ack',events[0].id,{message_id:'123'}]);assert.ok(!(await rpc('req_notifications',[dispatchToken,'list'])).some(e=>e.id===events[0].id));});
await db.exec('reset role');
// Isolated pgcrypto-HMAC substitute, cross-checked against Node crypto below.
await db.exec(`create schema extensions;create function extensions.hmac(p_data bytea,p_key bytea,p_alg text) returns bytea language plpgsql immutable as $$declare k bytea:=p_key;ip bytea:=decode(repeat('00',64),'hex');op bytea:=decode(repeat('00',64),'hex');i int;begin if p_alg<>'sha256' then raise exception 'unsupported';end if;if length(k)>64 then k:=sha256(k);end if;k:=k||decode(repeat('00',64-length(k)),'hex');for i in 0..63 loop ip:=set_byte(ip,i,get_byte(k,i)#54);op:=set_byte(op,i,get_byte(k,i)#92);end loop;return sha256(op||sha256(ip||p_data));end$$;`);
const {createHmac}=await import('node:crypto');assert.equal((await db.query("select encode(extensions.hmac(convert_to('fixture','UTF8'),convert_to('private fixture key','UTF8'),'sha256'),'hex') v")).rows[0].v,createHmac('sha256','private fixture key').update('fixture').digest('hex'));
const legacyToken=second.token,legacyId=second.request.id;
const shareSQL=await readFile(new URL('../supabase/share-links.sql',import.meta.url),'utf8').catch(()=>'');if(shareSQL)await db.exec(shareSQL);
await check('owner can retrieve the same recipient link without rotating legacy links',async()=>{
 await identity(owner,'authenticated');const before=(await rpc('req_owner',['get',legacyId,{}])).version;const a=await rpc('req_owner',['link',legacyId,{}]),b=await rpc('req_owner',['link',legacyId,{}]);assert.match(a.token,/^[a-f0-9]{64}$/);assert.equal(a.token,b.token);assert.equal((await rpc('req_owner',['get',legacyId,{}])).version,before);
 const listed=await rpc('req_owner',['list_links',null,{}]);assert.equal(listed.find(r=>r.id===legacyId).recipient_token,a.token);
 await identity();assert.equal((await rpc('req_public_read',[legacyToken])).id,legacyId);assert.equal((await rpc('req_public_read',[a.token])).id,legacyId);
 await assert.rejects(()=>rpc('req_owner',['link',legacyId,{}]),/owner|denied/i);await assert.rejects(()=>rpc('req_share_token',[legacyId]),/permission denied/i);
 await identity('11111111-1111-1111-1111-111111111111','authenticated');await assert.rejects(()=>rpc('req_owner',['list_links',null,{}]),/owner|denied/i);
});
await check('close preserves evidence; reopen preserves stable link; rotate revokes both link types',async()=>{
 await identity(owner,'authenticated');const a=await rpc('req_owner',['link',legacyId,{}]),before=await rpc('req_owner',['get',legacyId,{}]);await rpc('req_owner',['close',legacyId,{}]);const closed=await rpc('req_owner',['get',legacyId,{}]);assert.deepEqual(closed.rows,before.rows);assert.deepEqual(closed.answers,before.answers);assert.deepEqual(closed.attachments,before.attachments);
 await rpc('req_owner',['reopen',legacyId,{}]);assert.equal((await rpc('req_owner',['link',legacyId,{}])).token,a.token);const rotated=await rpc('req_owner',['rotate',legacyId,{}]);assert.equal((await rpc('req_owner',['link',legacyId,{}])).token,rotated.token);await identity();for(const t of [legacyToken,a.token])await assert.rejects(()=>rpc('req_public_read',[t]),/unavailable/i);assert.equal((await rpc('req_public_read',[rotated.token])).id,legacyId);
});
await check('new requests return retrievable links that authorize only their own private files',async()=>{
 await identity(owner,'authenticated');const created=await rpc('req_owner',['create',null,{...payload,title:'New stable-link fixture'}]);assert.match(created.token,/^[a-f0-9]{64}$/);assert.equal((await rpc('req_owner',['link',created.request.id,{}])).token,created.token);const expired=(await rpc('req_owner',['link',id,{}])).token;
 await identity();await assert.rejects(()=>rpc('req_public_read',[expired]),/unavailable/i);const f=await rpc('req_public_reserve_file',[created.token,'r1','stable-link.pdf',32,'application/pdf']);await db.query("select set_config('request.headers',$1,false)",[JSON.stringify({'x-request-token':created.token})]);await db.query('insert into storage.objects(bucket_id,name,metadata) values($1,$2,$3)',['request-files',f.path,{size:32,mimetype:'application/pdf'}]);await rpc('req_public_finish_file',[created.token,f.id]);assert.equal((await db.query('select count(*)::int n from storage.objects where name=$1',[f.path])).rows[0].n,1);await db.query("select set_config('request.headers',$1,false)",[JSON.stringify({'x-request-token':second.token})]);assert.equal((await db.query('select count(*)::int n from storage.objects where name=$1',[f.path])).rows[0].n,0);
});
await db.exec('reset role');await db.query("insert into public.req_notification_keys(name,token_hash) values('compose',encode(sha256(convert_to($1,'UTF8')),'hex'))",['c'.repeat(64)]);await db.exec(await readFile(new URL('../supabase/compose.sql',import.meta.url),'utf8'));
await check('native compose capability exposes only minimal task data and private link',async()=>{
 await identity();await assert.rejects(()=>rpc('req_compose',['d'.repeat(64),legacyId]),/unavailable/i);const r=await rpc('req_compose',['c'.repeat(64),legacyId]);assert.deepEqual(Object.keys(r).sort(),['expires_at','id','instructions','recipient','status','title','token']);assert.equal(r.id,legacyId);assert.equal((await rpc('req_public_read',[r.token])).id,legacyId);assert.equal(r.instructions,payload.instructions);
});
await check('native compose cannot invite closed submitted or expired tasks or mutate request data',async()=>{
 await identity(owner,'authenticated');const before=await rpc('req_owner',['get',legacyId,{}]);await rpc('req_owner',['close',legacyId,{}]);await identity();await assert.rejects(()=>rpc('req_compose',['c'.repeat(64),legacyId]),/unavailable/i);await assert.rejects(()=>rpc('req_compose',['c'.repeat(64),id]),/unavailable/i);await identity(owner,'authenticated');const after=await rpc('req_owner',['get',legacyId,{}]);assert.deepEqual(after.rows,before.rows);assert.deepEqual(after.answers,before.answers);assert.deepEqual(after.attachments,before.attachments);
});
console.log(JSON.stringify({passed,engine:'isolated PostgreSQL/PGlite',production:false}));await db.close();
