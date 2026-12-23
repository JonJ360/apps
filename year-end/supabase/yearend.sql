-- Year-End Close v1.0.0. New objects only; no existing grants/defaults changed.
create table public.yec_users (
 username text primary key check(username ~ '^[A-Z0-9][A-Z0-9_.-]{2,31}$'),
 password_hash text not null, created_at timestamptz not null default now(),
 failures integer not null default 0, locked_until timestamptz
);
create table public.yec_sessions (
 token_hash text primary key, username text not null references public.yec_users(username),
 expires_at timestamptz not null default now()+interval '7 days'
);
create table public.yec_workspaces (
 year integer primary key, source jsonb not null,
 overrides jsonb not null default '{}', versions jsonb not null default '{}', notes jsonb not null default '{}'
);
create table public.yec_events (
 id uuid primary key default gen_random_uuid(), username text not null references public.yec_users(username),
 year integer not null references public.yec_workspaces(year), row_id text not null, col text not null,
 company text not null, field text not null, action text not null,
 before_value text not null, after_value text not null, created_at timestamptz not null default clock_timestamp(),
 request_id uuid not null unique, request_hash text not null
);
alter table public.yec_users enable row level security;
alter table public.yec_sessions enable row level security;
alter table public.yec_workspaces enable row level security;
alter table public.yec_events enable row level security;
revoke all on public.yec_users,public.yec_sessions,public.yec_workspaces,public.yec_events from public,anon,authenticated,service_role;
create function public.yec_api(p_action text,p_token text default null,p_data jsonb default '{}')
returns jsonb language plpgsql security definer set search_path='' set statement_timeout='10s' as $$
declare
 u text; pass text; account public.yec_users; token text; w public.yec_workspaces;
 r jsonb; c jsonb; rowkey text; colkey text; k text; v text; old text; expected integer;
 rid uuid; fingerprint text; prior public.yec_events; hist jsonb;
begin
 if p_action in ('login','register') then
  u:=upper(trim(p_data->>'username')); pass:=p_data->>'password';
  if u is null or u !~ '^[A-Z0-9][A-Z0-9_.-]{2,31}$' or pass is null or length(pass) not between 4 and 64 then
   return jsonb_build_object('error','Use a 3–32 character username and a 4–64 character password.'); end if;
  if p_action='register' then
   if exists(select 1 from public.yec_users x where x.username=u) then
    return jsonb_build_object('error','Username already in use. Sign in or choose another.'); end if;
   insert into public.yec_users(username,password_hash) values(u,extensions.crypt(pass,extensions.gen_salt('bf',10)));
  end if;
  select * into account from public.yec_users x where x.username=u for update;
  if not found then return jsonb_build_object('error','Invalid username or password.'); end if;
  if account.locked_until>now() then return jsonb_build_object('error','Too many attempts. Try again in five minutes.'); end if;
  if extensions.crypt(pass,account.password_hash)<>account.password_hash then
   update public.yec_users x set failures=x.failures+1,locked_until=case when x.failures>=4 then now()+interval '5 minutes' else null end where x.username=u;
   return jsonb_build_object('error','Invalid username or password.'); end if;
  update public.yec_users x set failures=0,locked_until=null where x.username=u;
  token:=encode(extensions.gen_random_bytes(32),'hex');
  insert into public.yec_sessions(token_hash,username) values(encode(extensions.digest(token,'sha256'),'hex'),u);
  return jsonb_build_object('token',token,'user',u,'expires_at',now()+interval '7 days');
 end if;
 select x.username into u from public.yec_sessions x where x.token_hash=encode(extensions.digest(coalesce(p_token,''),'sha256'),'hex') and x.expires_at>now();
 if u is null then raise exception 'Sign in required.' using errcode='28000'; end if;
 if p_action='logout' then
  delete from public.yec_sessions x where x.token_hash=encode(extensions.digest(p_token,'sha256'),'hex');
  return jsonb_build_object('signed_out',true); end if;
 if p_action not in ('snapshot','set','set_note') then raise exception 'Unknown action'; end if;
 select * into w from public.yec_workspaces x where x.year=2026 for update;
 if not found then raise exception 'Checklist is not available'; end if;
 if p_action in ('set','set_note') then
  rowkey:=p_data->>'row'; colkey:=case when p_action='set_note' then 'note' else p_data->>'col' end;
  k:=rowkey||':'||colkey; v:=p_data->>'value'; rid:=(p_data->>'request_id')::uuid;
  if rid is null or k is null or v is null then raise exception 'Missing change fields'; end if;
  fingerprint:=encode(extensions.digest(p_action||p_data::text,'sha256'),'hex');
  select * into prior from public.yec_events x where x.request_id=rid;
  if found then
   if prior.username<>u or prior.request_hash<>fingerprint then raise exception 'Request identity mismatch'; end if;
  else
   select x.value into r from jsonb_array_elements(w.source#>'{years,2026,companies}') x where x.value->>'id'=rowkey;
   if r is null then raise exception 'Invalid company'; end if;
   expected:=(p_data->>'expected_version')::integer;
   if expected is null or expected<>coalesce((w.versions->>k)::integer,0) then
    raise exception 'Conflict: this item changed. Refresh before saving.' using errcode='40001'; end if;
   if p_action='set' then
    select x.value into c from jsonb_array_elements(w.source#>'{years,2026,columns}') x where x.value->>'key'=colkey;
    if c is null or v not in ('open','done') or r#>>array['cells',colkey]='na' then raise exception 'Invalid checklist change'; end if;
    old:=coalesce(w.overrides->>k,r#>>array['cells',colkey]);
    if old<>v then w.overrides:=jsonb_set(w.overrides,array[k],to_jsonb(v)); end if;
   else
    if length(v)>4000 then raise exception 'Notes are limited to 4000 characters'; end if;
    old:=coalesce(w.notes->>rowkey,'');
    if old<>v then w.notes:=jsonb_set(w.notes,array[rowkey],to_jsonb(v)); end if;
   end if;
   if old<>v then
    w.versions:=jsonb_set(w.versions,array[k],to_jsonb(expected+1));
    update public.yec_workspaces x set overrides=w.overrides,versions=w.versions,notes=w.notes where x.year=2026;
    insert into public.yec_events(username,year,row_id,col,company,field,action,before_value,after_value,request_id,request_hash)
    values(u,2026,rowkey,colkey,r->>'name',case when p_action='set_note' then 'Company note' else c->>'label' end,
     case when p_action='set_note' then case when v='' then 'Note cleared' else 'Note updated' end
          when v='done' then 'Checked · complete' else 'Unchecked · reopened' end,old,v,rid,fingerprint);
   end if;
  end if;
 end if;
 select coalesce(jsonb_agg(jsonb_build_object('id',x.id,'user',x.username,'row',x.row_id,'col',x.col,'company',x.company,'field',x.field,'action',x.action,'before',x.before_value,'after',x.after_value,'time',x.created_at) order by x.created_at desc,x.id),'[]'::jsonb)
 into hist from public.yec_events x where x.year=2026;
 return jsonb_build_object('source',w.source,'state',jsonb_build_object('user',u,'overrides',w.overrides,'versions',w.versions,'notes',w.notes,'events',hist));
end $$;
revoke all on function public.yec_api(text,text,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.yec_api(text,text,jsonb) to anon,authenticated;
comment on function public.yec_api(text,text,jsonb) is 'Year-End Close: independent user-selected accounts; account attribution is not verified personal identity. New app objects only.';
notify pgrst,'reload schema';
