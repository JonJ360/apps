-- Durable receipts include accepted no-ops without creating false change events.
create table public.yec_receipts(request_id uuid primary key,username text not null references public.yec_users(username),request_hash text not null,created_at timestamptz not null default now());
alter table public.yec_receipts enable row level security;
revoke all on public.yec_receipts from public,anon,authenticated,service_role;
alter function public.yec_api(text,text,jsonb) rename to yec_api_core;
revoke all on function public.yec_api_core(text,text,jsonb) from public,anon,authenticated,service_role;
create function public.yec_api(p_action text,p_token text default null,p_data jsonb default '{}')
returns jsonb language plpgsql security definer set search_path='' set statement_timeout='10s' as $$
declare u text;rid uuid;fp text;rec public.yec_receipts;result jsonb;initial text;
begin
 if p_action is null or p_action not in ('login','register','logout','snapshot','set','set_note') then raise exception 'Unknown action';end if;
 if p_action not in ('set','set_note') then return public.yec_api_core(p_action,p_token,p_data);end if;
 select s.username into u from public.yec_sessions s where s.token_hash=encode(extensions.digest(coalesce(p_token,''),'sha256'),'hex') and s.expires_at>now();
 if u is null then raise exception 'Sign in required.' using errcode='28000';end if;
 perform 1 from public.yec_workspaces w where w.year=2026 for update;
 rid:=(p_data->>'request_id')::uuid;
 if rid is null then raise exception 'Missing request identity';end if;
 fp:=encode(extensions.digest(p_action||p_data::text,'sha256'),'hex');
 select * into rec from public.yec_receipts q where q.request_id=rid;
 if found then
  if rec.username<>u or rec.request_hash<>fp then raise exception 'Request identity mismatch';end if;
  return public.yec_api_core('snapshot',p_token,'{}');
 end if;
 if p_action='set' then
  select r.value#>>array['cells',p_data->>'col'] into initial from public.yec_workspaces w,
   lateral jsonb_array_elements(w.source#>'{years,2026,companies}') r where w.year=2026 and r.value->>'id'=p_data->>'row';
  if initial is null or initial not in ('open','done','na') then raise exception 'Invalid checklist source cell';end if;
 end if;
 result:=public.yec_api_core(p_action,p_token,p_data);
 insert into public.yec_receipts(request_id,username,request_hash)values(rid,u,fp);
 return result;
end $$;
revoke all on function public.yec_api(text,text,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.yec_api(text,text,jsonb) to anon,authenticated;
notify pgrst,'reload schema';
