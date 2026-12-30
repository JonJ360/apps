-- Applied migration: year_end_d_day_isolated_workspace.
-- Additive only. Preserve existing Year-End users/sessions/functions/data.
-- Private source import is NOT part of this public repository.
create table public.dday_workspaces (like public.yec_workspaces including all);
create table public.dday_events (like public.yec_events including all);
create table public.dday_receipts (like public.yec_receipts including all);
alter table public.dday_events add foreign key(username) references public.yec_users(username);
alter table public.dday_events add foreign key(year) references public.dday_workspaces(year);
alter table public.dday_receipts add foreign key(username) references public.yec_users(username);
alter table public.dday_workspaces enable row level security;
alter table public.dday_events enable row level security;
alter table public.dday_receipts enable row level security;
revoke all on public.dday_workspaces,public.dday_events,public.dday_receipts from public,anon,authenticated,service_role;
do $migration$
declare definition text;
begin
 select pg_get_functiondef('public.yec_api_core(text,text,jsonb)'::regprocedure) into definition;
 definition:=replace(definition,'public.yec_api_core','public.dday_api_core');
 definition:=replace(definition,'public.yec_workspaces','public.dday_workspaces');
 definition:=replace(definition,'public.yec_events','public.dday_events');
 definition:=replace(definition,'public.yec_receipts','public.dday_receipts');
 execute definition;
 select pg_get_functiondef('public.yec_api(text,text,jsonb)'::regprocedure) into definition;
 definition:=replace(definition,'public.yec_api_core','public.dday_api_core');
 definition:=replace(definition,'public.yec_api(','public.dday_api(');
 definition:=replace(definition,'public.yec_workspaces','public.dday_workspaces');
 definition:=replace(definition,'public.yec_events','public.dday_events');
 definition:=replace(definition,'public.yec_receipts','public.dday_receipts');
 execute definition;
end $migration$;
revoke all on function public.dday_api_core(text,text,jsonb) from public,anon,authenticated,service_role;
revoke all on function public.dday_api(text,text,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.dday_api(text,text,jsonb) to anon,authenticated;
comment on function public.dday_api(text,text,jsonb) is 'Year End D-Day: isolated checklist data; reuses existing Year-End user/session identity, CAS, audit and UUID receipts. No GP writes.';
notify pgrst,'reload schema';
