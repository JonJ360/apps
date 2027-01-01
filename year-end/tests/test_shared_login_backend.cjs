// Local-only exact-owner bridge contract; never prints session material.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=process.env.PGLITE_ROOT||'C:/Users/jonj/AppData/Local/hermes/cache/scratch/yec-financial-test/node_modules/@electric-sql/pglite';
const {PGlite}=require(root+'/dist/index.cjs'),{pgcrypto}=require(root+'/dist/contrib/pgcrypto.cjs');
(async()=>{const db=new PGlite({extensions:{pgcrypto}});let checks=0;try{
await db.exec(`create role anon;create role authenticated;create role service_role;create schema extensions;create extension pgcrypto with schema extensions;create schema auth;
create table auth.users(id uuid primary key,email text,email_confirmed_at timestamptz,banned_until timestamptz);
create function auth.uid() returns uuid language sql stable as $$select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid$$;
grant usage on schema auth to authenticated;grant execute on function auth.uid() to authenticated;
create table public.yec_users(username text primary key,password_hash text,failures int,locked_until timestamptz);
create table public.yec_sessions(token_hash text primary key,username text references public.yec_users,expires_at timestamptz default now()+interval '7 days');
insert into public.yec_users values('JONJ','unchanged-synthetic',4,null);
insert into auth.users values('b605d98f-498e-4a94-94cf-e055ed2b5fcc','jonj@360-llc.com',now(),null);`);
const file=path.join(__dirname,'../supabase/yearend-shared-login.sql');assert.ok(fs.existsSync(file),'Exact-owner shared login bridge must exist');await db.exec(fs.readFileSync(file,'utf8'));
const one=async(s,a=[])=>Object.values((await db.query(s,a)).rows[0])[0];
const denied=async()=>{await assert.rejects(()=>db.query('select public.yec_shared_login()'),e=>e.code==='42501');checks++};
for(const r of ['anon','service_role']){await db.exec('set role '+r);await denied();await db.exec('reset role')}
assert.equal(await one("select has_function_privilege('authenticated','public.yec_shared_login()','execute')"),true);checks++;
assert.equal(await one("select exists(select 1 from pg_proc p,cross join lateral aclexplode(p.proacl) a where p.oid='public.yec_shared_login()'::regprocedure and a.grantee=0 and a.privilege_type='EXECUTE')".replace('p,cross','p cross')),false);checks++;
await db.exec('set role authenticated');await denied();
await db.query("select set_config('request.jwt.claim.sub',$1,false)",['11111111-1111-1111-1111-111111111111']);await denied();
await db.query("select set_config('request.jwt.claim.sub',$1,false)",['b605d98f-498e-4a94-94cf-e055ed2b5fcc']);
const result=await one('select public.yec_shared_login()');assert.equal(result.user,'JONJ');assert.match(result.token,/^[a-f0-9]{64}$/);checks++;
await db.exec('reset role');assert.equal(await one("select count(*)::int from public.yec_sessions where username='JONJ' and token_hash=encode(extensions.digest($1,'sha256'),'hex') and expires_at>now()+interval '6 days 23 hours' and expires_at<=now()+interval '7 days'",[result.token]),1);checks++;
assert.deepEqual(await one("select jsonb_build_array(password_hash,failures,locked_until) from public.yec_users where username='JONJ'"),['unchanged-synthetic',4,null]);checks++;
await db.exec("begin;update public.yec_users set failures=5,locked_until=now()+interval '5 minutes';set local role authenticated");assert.equal((await one('select public.yec_shared_login()')).user,'JONJ');checks++;await db.exec("reset role");assert.equal(await one("select failures=5 and locked_until>now() from public.yec_users where username='JONJ'"),true);checks++;await db.exec('rollback');
for(const change of ["delete from auth.users","update auth.users set email='other@example.com'","update auth.users set email_confirmed_at=null","update auth.users set banned_until=now()+interval '1 hour'","delete from public.yec_sessions;delete from public.yec_users"]){await db.exec('begin');await db.exec(change);await db.exec('set local role authenticated');await denied();await db.exec('rollback')}
await db.exec("update auth.users set banned_until=now()-interval '1 hour';update public.yec_users set locked_until=now()-interval '1 hour';set role authenticated");await one('select public.yec_shared_login()');checks++;
console.log('PASS '+checks+' local PGlite shared-login identity/privilege/session/unchanged-account checks');
}finally{await db.close()}})().catch(e=>{console.error(e.message);process.exit(1)});
