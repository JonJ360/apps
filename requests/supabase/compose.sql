-- Additive, read-only capability RPC. Apply after requests.sql, notifications.sql,
-- share-links.sql. Provision compose key hash separately; no secret in this file.
begin;
create function public.req_compose(p_token text,p_id uuid) returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare result jsonb;
begin
 if p_token is null or p_token !~ '^[a-f0-9]{64}$' or not exists (
  select 1 from public.req_notification_keys k where k.name='compose'
  and k.token_hash=encode(sha256(convert_to(p_token,'UTF8')),'hex')
 ) then raise exception 'Compose unavailable' using errcode='42501'; end if;
 select jsonb_build_object('id',t.id,'title',t.title,'instructions',t.instructions,
  'recipient',t.recipient,'status',t.status,'expires_at',t.expires_at,
  'token',public.req_share_token(t.id)) into result
 from public.req_tasks t where t.id=p_id
  and t.status in ('open','in_progress','needs_clarification')
  and (t.expires_at is null or t.expires_at>now());
 if result is null or result->>'token' is null then
  raise exception 'Compose unavailable' using errcode='42501';
 end if;
 return result;
end $$;
revoke all on function public.req_compose(text,uuid) from public,anon,authenticated,service_role;
grant execute on function public.req_compose(text,uuid) to anon,authenticated;
commit;
