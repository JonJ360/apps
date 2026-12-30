-- Add editable responsible-person overrides without changing source, tables, grants or shared auth.
-- Replaces only dday_api; dday_api_core and all yec objects remain unchanged.
create or replace function public.dday_api(p_action text,p_token text default null,p_data jsonb default '{}'::jsonb)
returns jsonb language plpgsql security definer set search_path='' set statement_timeout='10s'
as $function$
declare
 u text; rid uuid; fp text; rec public.dday_receipts; result jsonb; initial text;
 w public.dday_workspaces; task jsonb; rowkey text; k text; v text; old_owner text; expected integer;
begin
 if p_action is null or p_action not in ('login','register','logout','snapshot','set','set_note','set_owner') then raise exception 'Unknown action';end if;
 if p_action not in ('set','set_note','set_owner') then return public.dday_api_core(p_action,p_token,p_data);end if;
 select s.username into u from public.yec_sessions s where s.token_hash=encode(extensions.digest(coalesce(p_token,''),'sha256'),'hex') and s.expires_at>now();
 if u is null then raise exception 'Sign in required.' using errcode='28000';end if;
 select * into w from public.dday_workspaces x where x.year=2026 for update;
 if not found then raise exception 'Checklist is not available';end if;
 rid:=(p_data->>'request_id')::uuid;
 if rid is null then raise exception 'Missing request identity';end if;
 fp:=encode(extensions.digest(p_action||p_data::text,'sha256'),'hex');
 select * into rec from public.dday_receipts q where q.request_id=rid;
 if found then
  if rec.username<>u or rec.request_hash<>fp then raise exception 'Request identity mismatch';end if;
  return public.dday_api_core('snapshot',p_token,'{}');
 end if;
 if p_action='set_owner' then
  rowkey:=p_data->>'row';v:=p_data->>'value';k:=rowkey||':owner';
  if rowkey is null or v is null or length(v) not between 1 and 64 then raise exception 'Missing or invalid responsible person';end if;
  if p_data ? 'col' and p_data->>'col' is distinct from 'owner' then raise exception 'Invalid responsible-person field';end if;
  select r.value into task from jsonb_array_elements(w.source#>'{years,2026,companies}') r where r.value->>'id'=rowkey;
  if task is null then raise exception 'Invalid task';end if;
  if v not in ('Unassigned','Kelsey') and not exists(
   select 1 from jsonb_array_elements(w.source#>'{years,2026,companies}') r
   where coalesce(nullif(btrim(r.value->>'owner'),''),nullif(btrim(r.value->>'section'),''),'Unassigned')=v
  ) then raise exception 'Choose a responsible person from the checklist roster';end if;
  expected:=(p_data->>'expected_version')::integer;
  if expected is null or expected<0 or expected<>coalesce((w.versions->>k)::integer,0) then raise exception 'Conflict: this responsible person changed. Refresh before saving.' using errcode='40001';end if;
  old_owner:=coalesce(w.overrides->>k,nullif(btrim(task->>'owner'),''),nullif(btrim(task->>'section'),''),'Unassigned');
  if old_owner<>v then
   w.overrides:=jsonb_set(w.overrides,array[k],to_jsonb(v));
   w.versions:=jsonb_set(w.versions,array[k],to_jsonb(expected+1));
   update public.dday_workspaces x set overrides=w.overrides,versions=w.versions where x.year=2026;
   insert into public.dday_events(username,year,row_id,col,company,field,action,before_value,after_value,request_id,request_hash)
    values(u,2026,rowkey,'owner',task->>'name','Responsible Person','Reassigned task',old_owner,v,rid,fp);
  end if;
  insert into public.dday_receipts(request_id,username,request_hash) values(rid,u,fp);
  return public.dday_api_core('snapshot',p_token,'{}');
 end if;
 if p_action='set' then
  select r.value#>>array['cells',p_data->>'col'] into initial from jsonb_array_elements(w.source#>'{years,2026,companies}') r where r.value->>'id'=p_data->>'row';
  if initial is null or initial not in ('open','in_progress','done','na') then raise exception 'Invalid checklist source cell';end if;
 end if;
 result:=public.dday_api_core(p_action,p_token,p_data);
 insert into public.dday_receipts(request_id,username,request_hash) values(rid,u,fp);
 return result;
end $function$;
notify pgrst,'reload schema';
