-- Additive Year-End financial review. No existing function, ACL or policy changes.
-- Existing self-registration does NOT authorize private financials: JONJ only.
create table public.yec_financial_documents(
 id uuid primary key default gen_random_uuid(), company_id text not null, year integer not null check(year=2026),
 scope text not null, document_hash text not null unique check(document_hash ~ '^[a-f0-9]{64}$'),
 payload jsonb not null, imported_at timestamptz not null default clock_timestamp()
);
create table public.yec_financial_heads(
 company_id text not null,year integer not null,scope text not null,
 document_id uuid not null references public.yec_financial_documents(id),revision bigint not null default 1,
 primary key(company_id,year,scope)
);
create table public.yec_financial_reviews(
 document_id uuid not null references public.yec_financial_documents(id),account_key text not null,
 balance numeric not null, reviewed boolean not null default false,
 task_key text not null default '',task_version integer, evidence text not null default '',
 actor text,reviewed_at timestamptz,origin_document uuid references public.yec_financial_documents(id),
 primary key(document_id,account_key)
);
create table public.yec_financial_events(
 id uuid primary key default gen_random_uuid(),document_id uuid not null references public.yec_financial_documents(id),
 username text not null,action text not null,request_id uuid not null unique,request_hash text not null,
 detail jsonb not null,created_at timestamptz not null default clock_timestamp()
);
create table public.yec_financial_receipts(
 request_id uuid primary key,username text not null,request_hash text not null,created_at timestamptz not null default clock_timestamp()
);
alter table public.yec_financial_documents enable row level security;
alter table public.yec_financial_heads enable row level security;
alter table public.yec_financial_reviews enable row level security;
alter table public.yec_financial_events enable row level security;
alter table public.yec_financial_receipts enable row level security;
revoke all on public.yec_financial_documents,public.yec_financial_heads,public.yec_financial_reviews,public.yec_financial_events,public.yec_financial_receipts from public,anon,authenticated,service_role;
create function public.yec_financial_immutable() returns trigger language plpgsql set search_path='' as $$
begin raise exception 'Financial snapshots and audit history are immutable';end $$;
revoke all on function public.yec_financial_immutable() from public,anon,authenticated,service_role;
create trigger yec_financial_documents_immutable before update or delete on public.yec_financial_documents for each row execute function public.yec_financial_immutable();
create trigger yec_financial_events_immutable before update or delete on public.yec_financial_events for each row execute function public.yec_financial_immutable();
create trigger yec_financial_receipts_immutable before update or delete on public.yec_financial_receipts for each row execute function public.yec_financial_immutable();

-- Operator-only import, not callable by browser roles. Same lock order as checklist.
create function public.yec_financial_publish(p_doc jsonb) returns uuid
language plpgsql security definer set search_path='' set statement_timeout='15s' as $$
declare w public.yec_workspaces;h public.yec_financial_heads;d public.yec_financial_documents;
 new_id uuid; a jsonb; old_review public.yec_financial_reviews; task text;initial text;
begin
 select * into w from public.yec_workspaces where year=2026 for update;
 if not exists(select 1 from jsonb_array_elements(w.source#>'{years,2026,companies}') x where x->>'id'=p_doc->>'company_id') then raise exception 'Unknown company';end if;
 if p_doc->>'year' is distinct from '2026' or nullif(p_doc->>'scope','') is null or nullif(p_doc->>'cutoff','') is null or
    jsonb_typeof(p_doc->'accounts') is distinct from 'array' or jsonb_typeof(p_doc->'balance') is distinct from 'array' or
    jsonb_array_length(p_doc->'accounts')=0 then raise exception 'Invalid financial document';end if;
 if (select count(*) from jsonb_array_elements(p_doc->'accounts'))<>(select count(distinct x->>'key') from jsonb_array_elements(p_doc->'accounts') x) then raise exception 'Duplicate account';end if;
 select * into d from public.yec_financial_documents where document_hash=p_doc->>'document_hash';
 if found then if d.payload<>p_doc then raise exception 'Document hash collision';end if;return d.id;end if;
 select * into h from public.yec_financial_heads where company_id=p_doc->>'company_id' and year=2026 and scope=p_doc->>'scope' for update;
 insert into public.yec_financial_documents(company_id,year,scope,document_hash,payload)
 values(p_doc->>'company_id',2026,p_doc->>'scope',p_doc->>'document_hash',p_doc) returning id into new_id;
 for a in select value from jsonb_array_elements(p_doc->'accounts') loop
  if a->>'key' is null or a->>'key' !~ '^[a-f0-9]{64}$' or a->>'number' is null or a->>'balance' is null or a->>'required_task' not in ('','G') then raise exception 'Invalid account identity';end if;
  select * into old_review from public.yec_financial_reviews where document_id=h.document_id and account_key=a->>'key';
  task:=coalesce(old_review.task_key,'');
  select coalesce(w.overrides->>(p_doc->>'company_id'||':'||task),x#>>array['cells',task]) into initial from jsonb_array_elements(w.source#>'{years,2026,companies}') x where x->>'id'=p_doc->>'company_id';
  if old_review.reviewed and old_review.balance=(a->>'balance')::numeric and
     (task='' or (initial='done' and coalesce((w.versions->>(p_doc->>'company_id'||':'||task))::integer,0)=old_review.task_version)) and
     (a->>'required_task'='' or task=a->>'required_task') then
   insert into public.yec_financial_reviews values(new_id,a->>'key',(a->>'balance')::numeric,true,task,old_review.task_version,old_review.evidence,old_review.actor,old_review.reviewed_at,coalesce(old_review.origin_document,h.document_id));
  else insert into public.yec_financial_reviews(document_id,account_key,balance) values(new_id,a->>'key',(a->>'balance')::numeric);end if;
 end loop;
 insert into public.yec_financial_heads(company_id,year,scope,document_id) values(p_doc->>'company_id',2026,p_doc->>'scope',new_id)
 on conflict(company_id,year,scope) do update set document_id=excluded.document_id,revision=yec_financial_heads.revision+1;
 insert into public.yec_financial_events(document_id,username,action,request_id,request_hash,detail)
 values(new_id,'SOURCE_IMPORT','Imported immutable source',gen_random_uuid(),p_doc->>'document_hash',jsonb_build_object('prior_document',h.document_id,'source_hash',p_doc->>'source_hash','cutoff',p_doc->>'cutoff'));
 return new_id;
end $$;
revoke all on function public.yec_financial_publish(jsonb) from public,anon,authenticated,service_role;

create function public.yec_financial_api(p_action text,p_token text default null,p_data jsonb default '{}') returns jsonb
language plpgsql security definer set search_path='' set statement_timeout='15s' as $$
declare u text;w public.yec_workspaces;h public.yec_financial_heads;d public.yec_financial_documents;
 rid uuid;fp text;rec public.yec_financial_receipts;rowdata jsonb;task text;taskver integer;initial text;
 desired boolean;before_state jsonb;reviews jsonb;history jsonb;versions jsonb;companies jsonb;selected_id uuid;
begin
 select username into u from public.yec_sessions where token_hash=encode(extensions.digest(coalesce(p_token,''),'sha256'),'hex') and expires_at>now();
 if u is null then raise exception 'Year-End session expired. Sign in again.' using errcode='28000';end if;
 if u<>'JONJ' then raise exception 'Private financial review requires the existing JONJ account.' using errcode='42501';end if;
 if p_action not in ('snapshot','review') or p_action is null then raise exception 'Unknown action';end if;
 select * into w from public.yec_workspaces where year=2026 for update;
 select coalesce(jsonb_agg(jsonb_build_object('company_id',x.company_id,'document_id',x.document_id,'scope',x.scope) order by x.company_id,x.scope),'[]'::jsonb) into companies from public.yec_financial_heads x;
 if p_data->>'company_id' is null then return jsonb_build_object('companies',companies);end if;
 select * into h from public.yec_financial_heads x where x.company_id=p_data->>'company_id' and x.year=2026 and (p_data->>'scope' is null or x.scope=p_data->>'scope') order by x.scope limit 1 for update;
 if h.document_id is null then return jsonb_build_object('companies',companies,'document',null,'versions','[]'::jsonb);end if;
 selected_id:=coalesce((p_data->>'document_id')::uuid,h.document_id);
 select * into d from public.yec_financial_documents where id=selected_id and company_id=h.company_id and scope=h.scope;
 if d.id is null then raise exception 'Unknown financial version';end if;
 if p_action='review' then
  rid:=(p_data->>'request_id')::uuid;fp:=encode(extensions.digest(p_action||p_data::text,'sha256'),'hex');
  if rid is null then raise exception 'Missing request identity';end if;
  select * into rec from public.yec_financial_receipts where request_id=rid;
  if found then
   if rec.username<>u or rec.request_hash<>fp then raise exception 'Request identity mismatch';end if;
  else
   if d.id<>h.document_id or (p_data->>'expected_revision')::bigint is distinct from h.revision then raise exception 'Financial version changed. Refresh before reviewing.' using errcode='40001';end if;
   if jsonb_typeof(p_data->'reviewed') is distinct from 'boolean' then raise exception 'Invalid review state';end if;
   desired:=(p_data->>'reviewed')::boolean;
   select value into rowdata from jsonb_array_elements(d.payload->'balance') where value->>'id'=p_data->>'row_id';
   if rowdata is null or (rowdata->>'reviewable')::boolean is distinct from true or jsonb_array_length(rowdata->'accounts')=0 then raise exception 'This row has no verified backing-account review scope';end if;
   task:=coalesce(p_data->>'task_key','');
   if task not in ('','G') then raise exception 'Unsupported task link';end if;
   if desired and exists(select 1 from jsonb_array_elements(d.payload->'accounts') a where (rowdata->'accounts') ? (a->>'key') and a->>'required_task'='G') and task<>'G' then raise exception 'Paid-in-capital review requires an explicit completed owner-allocation task link';end if;
   if task<>'' and desired then
    select coalesce(w.overrides->>(h.company_id||':'||task),x#>>array['cells',task]) into initial from jsonb_array_elements(w.source#>'{years,2026,companies}') x where x->>'id'=h.company_id;
    taskver:=coalesce((w.versions->>(h.company_id||':'||task))::integer,0);
    if (p_data->>'expected_task_version')::integer is distinct from taskver then raise exception 'Owner-allocation task changed. Refresh and rereview evidence before linking.' using errcode='40001';end if;
    if initial is distinct from 'done' or length(trim(coalesce(p_data->>'evidence','')))<8 then raise exception 'Task must be complete and reviewed source-value evidence must be supplied';end if;
   end if;
   if length(coalesce(p_data->>'evidence',''))>2000 then raise exception 'Evidence is limited to 2000 characters';end if;
   select jsonb_agg(to_jsonb(r)) into before_state from public.yec_financial_reviews r where document_id=d.id and rowdata->'accounts' ? account_key;
   -- Accepted no-ops get receipts but no invented review event.
   if exists(select 1 from public.yec_financial_reviews r where document_id=d.id and rowdata->'accounts' ? account_key and
      (r.reviewed is distinct from desired or (desired and (r.task_key<>task or r.evidence<>coalesce(p_data->>'evidence','') or r.task_version is distinct from taskver)))) then
    update public.yec_financial_reviews set reviewed=desired,task_key=case when desired then task else '' end,task_version=case when desired then taskver else null end,
       evidence=case when desired then coalesce(p_data->>'evidence','') else '' end,actor=u,reviewed_at=clock_timestamp(),origin_document=d.id
       where document_id=d.id and rowdata->'accounts' ? account_key;
    update public.yec_financial_heads set revision=revision+1 where company_id=h.company_id and year=2026 and scope=h.scope returning * into h;
    insert into public.yec_financial_events(document_id,username,action,request_id,request_hash,detail)
    values(d.id,u,case when desired then 'Row reviewed' else 'Row reopened' end,rid,fp,jsonb_build_object('row_id',rowdata->>'id','accounts',rowdata->'accounts','before',before_state,'reviewed',desired,'task_key',task,'task_version',taskver,'evidence',coalesce(p_data->>'evidence','')));
   end if;
   insert into public.yec_financial_receipts(request_id,username,request_hash) values(rid,u,fp);
  end if;
 end if;
 select coalesce(jsonb_agg(to_jsonb(r)||jsonb_build_object('effective_reviewed',r.reviewed and (d.id<>h.document_id or r.task_key='' or (
    coalesce(w.overrides->>(d.company_id||':'||r.task_key),company.value#>>array['cells',r.task_key])='done' and
    coalesce((w.versions->>(d.company_id||':'||r.task_key))::integer,0)=r.task_version)))),'[]'::jsonb)
 into reviews from public.yec_financial_reviews r
 cross join lateral (select value from jsonb_array_elements(w.source#>'{years,2026,companies}') where value->>'id'=d.company_id) company
 where r.document_id=d.id;
 select coalesce(jsonb_agg(jsonb_build_object('id',x.id,'time',x.imported_at,'cutoff',x.payload->>'cutoff','source_as_of',x.payload->>'source_as_of','export_version',x.payload->>'export_version','current',x.id=h.document_id) order by x.imported_at desc),'[]'::jsonb) into versions from public.yec_financial_documents x where company_id=h.company_id and scope=h.scope;
 select coalesce(jsonb_agg(to_jsonb(e) order by e.created_at desc),'[]'::jsonb) into history from public.yec_financial_events e where e.document_id=d.id;
 return jsonb_build_object('companies',companies,'document',d.payload,'document_id',d.id,'current',d.id=h.document_id,'revision',h.revision,'task_g_version',coalesce((w.versions->>(d.company_id||':G'))::integer,0),'reviews',reviews,'versions',versions,'events',history);
end $$;
revoke all on function public.yec_financial_api(text,text,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.yec_financial_api(text,text,jsonb) to anon,authenticated;
comment on function public.yec_financial_api(text,text,jsonb) is 'Private 2026 immutable financial sources and audited line review; existing JONJ opaque session only. Does not complete checklist tasks or CPA delivery.';
notify pgrst,'reload schema';
