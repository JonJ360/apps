-- Additive notification capability. Apply AFTER requests.sql as its trusted owner.
-- Provision only the SHA-256 hash of a random 64-lowercase-hex dispatcher token
-- in req_notification_keys(name='dispatcher') through a separate secure channel.
-- No seed token, cron, global ACL changes, or live delivery is included here.
begin;
create table public.req_notification_keys (
 name text primary key,
 token_hash text not null check (token_hash ~ '^[a-f0-9]{64}$')
);
create table public.req_notification_sent (
 event_id bigint primary key references public.req_events(id),
 receipt jsonb not null check (jsonb_typeof(receipt)='object'),
 created_at timestamptz not null default now()
);
alter table public.req_notification_keys enable row level security;
alter table public.req_notification_sent enable row level security;
-- Remove inherited defaults, including TRUNCATE/TRIGGER/MAINTAIN where available.
revoke all on public.req_notification_keys, public.req_notification_sent from public,anon,authenticated,service_role;

create function public.req_notifications(
 p_token text, p_action text, p_event_id bigint default null,
 p_receipt jsonb default null
) returns jsonb language plpgsql security definer set search_path='' as $$
begin
 if p_token is null or p_token !~ '^[a-f0-9]{64}$' or not exists (
  select 1 from public.req_notification_keys k
  where k.name='dispatcher'
   and k.token_hash=pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(p_token,'UTF8')),'hex')
 ) then
  raise exception 'Notification access denied' using errcode='42501';
 end if;
 if p_action='list' then
  return coalesce((select pg_catalog.jsonb_agg(x.summary order by x.event_id) from (
   select e.id as event_id, pg_catalog.jsonb_build_object(
    'id',e.id,'title',t.title,'recipient',t.recipient,
    'request_id',e.request_id,'created_at',e.created_at,
    'answered_rows',(select count(*) from pg_catalog.jsonb_each(
      case when pg_catalog.jsonb_typeof(e.snapshot)='object' then e.snapshot else '{}'::jsonb end
     ) a where pg_catalog.jsonb_typeof(a.value)='object' and exists (select 1 from pg_catalog.jsonb_each_text(a.value) v where pg_catalog.length(pg_catalog.btrim(v.value))>0)),
    'row_count',pg_catalog.jsonb_array_length(t.rows)
   ) as summary
   from public.req_events e join public.req_tasks t on t.id=e.request_id
   where e.kind='submitted' and not exists (
    select 1 from public.req_notification_sent s where s.event_id=e.id
   ) order by e.id limit 20
  ) x),'[]'::jsonb);
 elsif p_action='ack' then
  if p_event_id is null or not exists (
   select 1 from public.req_events e where e.id=p_event_id and e.kind='submitted'
  ) then raise exception 'Submitted event unavailable'; end if;
  -- Store only a bounded Telegram message receipt, never arbitrary payload data.
  if p_receipt is null or pg_catalog.jsonb_typeof(p_receipt) is distinct from 'object'
   or p_receipt->>'message_id' is null or p_receipt->>'message_id' !~ '^[1-9][0-9]{0,19}$'
   or (p_receipt-'message_id')<>'{}'::jsonb then
   raise exception 'Invalid notification receipt';
  end if;
  insert into public.req_notification_sent(event_id,receipt) values(p_event_id,p_receipt)
   on conflict(event_id) do nothing;
  return 'true'::jsonb;
 end if;
 raise exception 'Unknown notification action';
end $$;
revoke all on function public.req_notifications(text,text,bigint,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.req_notifications(text,text,bigint,jsonb) to anon,authenticated;
commit;
