-- 360 Requests v1.0. Additive objects only. No GP access. Owner verified from auth.users.
begin;
create table public.req_tasks (
 id uuid primary key default gen_random_uuid(), title text not null check(length(title) between 1 and 200),
 instructions text not null default '', recipient text not null default '',
 columns jsonb not null, rows jsonb not null, answers jsonb not null default '{}',
 token_hash text not null unique, status text not null default 'open' check(status in ('open','in_progress','submitted','closed','needs_clarification')),
 version integer not null default 1, created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 expires_at timestamptz, submitted_at timestamptz
);
create table public.req_attachments (
 id uuid primary key default gen_random_uuid(), request_id uuid not null references public.req_tasks(id), row_id text not null,
 name text not null, path text unique not null, size integer not null check(size>0 and size<=10485760), mime text not null,
 status text not null default 'pending' check(status in ('pending','ready')), created_at timestamptz not null default now()
);
create table public.req_events (
 id bigint generated always as identity primary key, request_id uuid not null references public.req_tasks(id),
 kind text not null, actor text not null, created_at timestamptz not null default now(), version integer not null,
 snapshot jsonb not null default '{}'
);
alter table public.req_tasks enable row level security;
alter table public.req_attachments enable row level security;
alter table public.req_events enable row level security;
revoke all on public.req_tasks,public.req_attachments,public.req_events from public,anon,authenticated,service_role;
revoke all on sequence public.req_events_id_seq from public,anon,authenticated,service_role;

create function public.req_is_owner() returns boolean language sql stable set search_path='' as $$
 select coalesce(auth.uid()='b605d98f-498e-4a94-94cf-e055ed2b5fcc'::uuid,false)
$$;
create function public.req_token_id(p_token text) returns uuid language sql stable security definer set search_path='' as $$
 select t.id from public.req_tasks t where p_token ~ '^[a-f0-9]{64}$'
 and t.token_hash=encode(sha256(convert_to(p_token,'UTF8')),'hex') and (t.expires_at is null or t.expires_at>now())
$$;
create function public.req_view(p_id uuid) returns jsonb language sql stable security definer set search_path='' as $$
 select (to_jsonb(t)-'token_hash')||jsonb_build_object('attachments',coalesce((select jsonb_agg(to_jsonb(a)-'request_id' order by a.created_at) from public.req_attachments a where a.request_id=t.id and a.status='ready'),'[]'::jsonb),'pending_attachments',coalesce((select jsonb_agg(to_jsonb(a)-'request_id' order by a.created_at) from public.req_attachments a where a.request_id=t.id and a.status='pending' and (a.created_at>now()-interval '15 minutes' or exists(select 1 from storage.objects o where o.bucket_id='request-files' and o.name=a.path))),'[]'::jsonb)) from public.req_tasks t where t.id=p_id
$$;
create function public.req_public_read(p_token text) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare v_id uuid;begin
 v_id:=public.req_token_id(p_token); if v_id is null then raise exception 'Request unavailable'; end if;
 return public.req_view(v_id);
end $$;

create function public.req_owner(p_action text,p_id uuid default null,p_payload jsonb default '{}') returns jsonb language plpgsql security definer set search_path='' as $$
declare v_token text; v_task public.req_tasks; v_col jsonb; v_row jsonb; v_keys text[]:='{}'; v_ids text[]:='{}'; v_key text;
begin
 if not public.req_is_owner() then raise exception 'Owner access denied' using errcode='42501'; end if;
 if p_action='list' then
  return coalesce((select jsonb_agg(jsonb_build_object('id',t.id,'title',t.title,'recipient',t.recipient,'status',t.status,'updated_at',t.updated_at,'submitted_at',t.submitted_at,'version',t.version) order by t.updated_at desc) from public.req_tasks t),'[]'::jsonb);
 end if;
 if p_action='create' then
  if jsonb_typeof(p_payload)<>'object' or coalesce(length(trim(p_payload->>'title')),0) not between 1 and 200
   or length(coalesce(p_payload->>'instructions',''))>10000 or length(coalesce(p_payload->>'recipient',''))>200
   or jsonb_typeof(p_payload->'columns') is distinct from 'array' or jsonb_typeof(p_payload->'rows') is distinct from 'array'
   or jsonb_array_length(p_payload->'columns') not between 1 and 20 or jsonb_array_length(p_payload->'rows') not between 1 and 500
   or octet_length(p_payload::text)>2000000 then raise exception 'Invalid request definition'; end if;
  for v_col in select value from jsonb_array_elements(p_payload->'columns') loop
   v_key:=v_col->>'key';
   if v_key is null or v_key !~ '^[a-z][a-z0-9_]{0,39}$' or v_key=any(v_keys) or coalesce(length(v_col->>'label'),0) not between 1 and 100
    or jsonb_typeof(v_col->'editable') is distinct from 'boolean' or coalesce(v_col->>'type','') not in ('text','textarea','select')
    then raise exception 'Invalid column'; end if;
   if v_col->>'type'='select' and (jsonb_typeof(v_col->'options') is distinct from 'array' or jsonb_array_length(v_col->'options') not between 1 and 30) then raise exception 'Invalid select column';end if;
   v_keys:=array_append(v_keys,v_key);
  end loop;
  for v_row in select value from jsonb_array_elements(p_payload->'rows') loop
   v_key:=v_row->>'id';
   if v_key is null or v_key !~ '^[a-zA-Z0-9_-]{1,64}$' or v_key=any(v_ids) or jsonb_typeof(v_row->'cells') is distinct from 'object' then raise exception 'Invalid row';end if;
   if exists(select 1 from jsonb_each(v_row->'cells') c where not(c.key=any(v_keys)) or jsonb_typeof(c.value)<>'string' or length(c.value#>>'{}')>10000) then raise exception 'Invalid source cell'; end if;
   v_ids:=array_append(v_ids,v_key);
  end loop;
  v_token:=replace(gen_random_uuid()::text,'-','')||replace(gen_random_uuid()::text,'-','');
  insert into public.req_tasks(title,instructions,recipient,columns,rows,token_hash,expires_at)
   values(trim(p_payload->>'title'),coalesce(p_payload->>'instructions',''),coalesce(p_payload->>'recipient',''),p_payload->'columns',p_payload->'rows',encode(sha256(convert_to(v_token,'UTF8')),'hex'),nullif(p_payload->>'expires_at','')::timestamptz) returning * into v_task;
  insert into public.req_events(request_id,kind,actor,version) values(v_task.id,'created','owner',v_task.version);
  return jsonb_build_object('request',public.req_view(v_task.id),'token',v_token);
 end if;
 select * into v_task from public.req_tasks where id=p_id for update;
 if not found then raise exception 'Request unavailable';end if;
 if p_action='get' then return public.req_view(p_id);end if;
 if p_action='history' then return coalesce((select jsonb_agg(to_jsonb(e) order by e.id) from public.req_events e where e.request_id=p_id),'[]');end if;
 if p_action='rotate' then
  v_token:=replace(gen_random_uuid()::text,'-','')||replace(gen_random_uuid()::text,'-','');
  update public.req_tasks set token_hash=encode(sha256(convert_to(v_token,'UTF8')),'hex'),version=version+1,updated_at=now() where id=p_id;
 elsif p_action='close' then update public.req_tasks set status='closed',version=version+1,updated_at=now() where id=p_id;
 elsif p_action='reopen' then update public.req_tasks set status='needs_clarification',version=version+1,updated_at=now() where id=p_id;
 else raise exception 'Unknown action'; end if;
 insert into public.req_events(request_id,kind,actor,version) select id,p_action,'owner',version from public.req_tasks where id=p_id;
 if p_action='rotate' then return jsonb_build_object('request',public.req_view(p_id),'token',v_token);end if;
 return public.req_view(p_id);
end $$;

create function public.req_public_save(p_token text,p_answers jsonb,p_version integer,p_submit boolean default false) returns jsonb language plpgsql security definer set search_path='' as $$
declare v_id uuid;v_task public.req_tasks;v_row record;v_answer record;v_col jsonb;
begin
 v_id:=public.req_token_id(p_token);if v_id is null then raise exception 'Request unavailable';end if;
 select * into v_task from public.req_tasks where id=v_id for update;
 if public.req_token_id(p_token) is distinct from v_id then raise exception 'Request unavailable';end if;
 if v_task.status in ('submitted','closed') then raise exception 'Request locked';end if;
 if p_version is distinct from v_task.version then raise exception 'Version conflict: request changed; reload before editing' using errcode='PT409';end if;
 if jsonb_typeof(p_answers) is distinct from 'object' or octet_length(p_answers::text)>2000000 then raise exception 'Invalid answers';end if;
 for v_row in select * from jsonb_each(p_answers) loop
  if not exists(select 1 from jsonb_array_elements(v_task.rows) r where r->>'id'=v_row.key) then raise exception 'Unknown row';end if;
  if jsonb_typeof(v_row.value) is distinct from 'object' then raise exception 'Invalid row answers';end if;
  for v_answer in select * from jsonb_each(v_row.value) loop
   select c into v_col from jsonb_array_elements(v_task.columns) c where c->>'key'=v_answer.key and c->>'editable'='true';
   if v_col is null or jsonb_typeof(v_answer.value)<>'string' or length(v_answer.value#>>'{}')>10000 then raise exception 'Invalid answer column';end if;
   if v_col->>'type'='select' and v_answer.value#>>'{}'<>'' and not (v_col->'options' ? (v_answer.value#>>'{}')) then raise exception 'Invalid selected answer';end if;
  end loop;
 end loop;
 if p_submit and exists(select 1 from public.req_attachments a where a.request_id=v_id and a.status='pending' and (a.created_at>now()-interval '15 minutes' or exists(select 1 from storage.objects o where o.bucket_id='request-files' and o.name=a.path))) then raise exception 'Pending upload: finish uploads before submitting';end if;
 update public.req_tasks set answers=p_answers,version=version+1,status=case when p_submit then 'submitted' else 'in_progress' end,
  submitted_at=case when p_submit then now() else submitted_at end,updated_at=now() where id=v_id returning * into v_task;
 insert into public.req_events(request_id,kind,actor,version,snapshot) values(v_id,case when p_submit then 'submitted' else 'saved' end,'private_link_unverified',v_task.version,case when p_submit then p_answers else '{}'::jsonb end);
 return public.req_view(v_id);
end $$;

create function public.req_public_reserve_file(p_token text,p_row_id text,p_name text,p_size integer,p_mime text) returns jsonb language plpgsql security definer set search_path='' as $$
declare v_id uuid;v_task public.req_tasks;v_file uuid:=gen_random_uuid();v_path text;
begin
 v_id:=public.req_token_id(p_token);if v_id is null then raise exception 'Request unavailable';end if;
 select * into v_task from public.req_tasks where id=v_id for update;
 if public.req_token_id(p_token) is distinct from v_id then raise exception 'Request unavailable';end if;
 if v_task.status in ('submitted','closed') then raise exception 'Request locked';end if;
 if not exists(select 1 from jsonb_array_elements(v_task.rows) r where r->>'id'=p_row_id) then raise exception 'Unknown row';end if;
 if p_size is null or p_size not between 1 and 10485760 or coalesce(length(p_name),0) not between 1 and 200 or p_name ~ '[\\/]' or p_mime is null or p_mime not in ('application/pdf','image/jpeg','image/png','image/webp','text/plain','text/csv','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','application/vnd.openxmlformats-officedocument.wordprocessingml.document') then raise exception 'Invalid file type or size';end if;
 if (select count(*) from public.req_attachments a where request_id=v_id and (a.status='ready' or a.created_at>now()-interval '15 minutes' or exists(select 1 from storage.objects o where o.bucket_id='request-files' and o.name=a.path)))>=200 then raise exception 'File limit reached';end if;
 if (select coalesce(sum(a.size),0) from public.req_attachments a where request_id=v_id and (a.status='ready' or a.created_at>now()-interval '15 minutes' or exists(select 1 from storage.objects o where o.bucket_id='request-files' and o.name=a.path)))+p_size>104857600 then raise exception 'Request file size limit reached';end if;
 if (select count(*) from public.req_attachments where request_id=v_id and created_at>now()-interval '1 minute')>=30 then raise exception 'File reservation rate limit; retry later';end if;
 v_path:=v_id::text||'/'||v_file::text;
 insert into public.req_attachments(id,request_id,row_id,name,path,size,mime) values(v_file,v_id,p_row_id,p_name,v_path,p_size,p_mime);
 return jsonb_build_object('id',v_file,'path',v_path);
end $$;
create function public.req_public_finish_file(p_token text,p_attachment_id uuid) returns jsonb language plpgsql security definer set search_path='' as $$
declare v_id uuid;v_task public.req_tasks;v_file public.req_attachments;
begin
 v_id:=public.req_token_id(p_token);if v_id is null then raise exception 'Request unavailable';end if;
 select * into v_task from public.req_tasks where id=v_id for update;
 if public.req_token_id(p_token) is distinct from v_id then raise exception 'Request unavailable';end if;
 if v_task.status in ('submitted','closed') then raise exception 'Request locked';end if;
 select * into v_file from public.req_attachments where id=p_attachment_id and request_id=v_id;
 if not found then raise exception 'File unavailable';end if;
 if not exists(select 1 from storage.objects o where o.bucket_id='request-files' and o.name=v_file.path and (o.metadata->>'size')::bigint=v_file.size and o.metadata->>'mimetype'=v_file.mime) then raise exception 'File upload not verified';end if;
 update public.req_attachments set status='ready' where id=p_attachment_id returning * into v_file;
 return to_jsonb(v_file)-'request_id';
end $$;

create function public.req_public_cancel_file(p_token text,p_attachment_id uuid) returns boolean language plpgsql security definer set search_path='' as $$
declare v_id uuid;begin
 v_id:=public.req_token_id(p_token);if v_id is null then raise exception 'Request unavailable';end if;
 perform 1 from public.req_tasks where id=v_id for update;
 if public.req_token_id(p_token) is distinct from v_id then raise exception 'Request unavailable';end if;
 delete from public.req_attachments a where a.id=p_attachment_id and a.request_id=v_id and a.status='pending' and not exists(select 1 from storage.objects o where o.bucket_id='request-files' and o.name=a.path);
 return found;
end $$;
revoke all on function public.req_public_cancel_file(text,uuid) from public,anon,authenticated,service_role;
grant execute on function public.req_public_cancel_file(text,uuid) to anon,authenticated;

create function public.req_storage_allowed(p_path text,p_write boolean) returns boolean language plpgsql stable security definer set search_path='' as $$
declare v_token text;v_id uuid;begin
 if public.req_is_owner() and not p_write then return exists(select 1 from public.req_attachments a where a.path=p_path and a.status='ready');end if;
 begin v_token:=current_setting('request.headers',true)::jsonb->>'x-request-token';exception when others then return false;end;
 v_id:=public.req_token_id(v_token);if v_id is null then return false;end if;
 return exists(select 1 from public.req_attachments a join public.req_tasks t on t.id=a.request_id where a.request_id=v_id and a.path=p_path and
  case when p_write then a.status='pending' and a.created_at>now()-interval '15 minutes' and t.status not in ('submitted','closed') else a.status='ready' end);
end $$;
create function public.req_file_matches(p_path text,p_metadata jsonb) returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.req_attachments a where a.path=p_path and coalesce(p_metadata->>'size',p_metadata->>'contentLength')=a.size::text and p_metadata->>'mimetype'=a.mime)
$$;
revoke all on function public.req_file_matches(text,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.req_file_matches(text,jsonb) to anon,authenticated;
insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types) values('request-files','request-files',false,10485760,array['application/pdf','image/jpeg','image/png','image/webp','text/plain','text/csv','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','application/vnd.openxmlformats-officedocument.wordprocessingml.document']);
create policy req_file_read on storage.objects for select to anon,authenticated using(bucket_id='request-files' and public.req_storage_allowed(name,false));
create policy req_file_insert on storage.objects for insert to anon,authenticated with check(bucket_id='request-files' and public.req_storage_allowed(name,true) and public.req_file_matches(name,metadata));
-- Existing policies are bucket-scoped. No UPDATE/DELETE grant for this bucket; originals immutable.
revoke all on function public.req_is_owner(),public.req_token_id(text),public.req_view(uuid),public.req_public_read(text),public.req_owner(text,uuid,jsonb),public.req_public_save(text,jsonb,integer,boolean),public.req_public_reserve_file(text,text,text,integer,text),public.req_public_finish_file(text,uuid),public.req_storage_allowed(text,boolean) from public,anon,authenticated,service_role;
grant execute on function public.req_is_owner(),public.req_public_read(text),public.req_public_save(text,jsonb,integer,boolean),public.req_public_reserve_file(text,text,text,integer,text),public.req_public_finish_file(text,uuid),public.req_storage_allowed(text,boolean) to anon,authenticated;
grant execute on function public.req_owner(text,uuid,jsonb) to authenticated;
commit;
