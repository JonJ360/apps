-- Additive stable owner-retrievable recipient links. Apply AFTER requests.sql and notifications.sql.
-- Existing links remain valid. Explicit rotation revokes both legacy and derived links.
-- No task rows, answers, file policies, existing grants or dispatcher secret are changed.
begin;
insert into public.req_notification_keys(name,token_hash)
 values('recipient_links',encode(sha256(convert_to(gen_random_uuid()::text||gen_random_uuid()::text,'UTF8')),'hex'))
 on conflict(name) do nothing;
-- token_hash for recipient_links is random server key material, NOT a dispatcher credential.
-- Private-key table stays fully revoked. This helper is internal, never RPC-accessible.
create function public.req_share_token(p_id uuid) returns text language sql stable security definer set search_path='' as $$
 select encode(extensions.hmac(convert_to('360-request-link-v1:'||t.id::text||':'||t.token_hash,'UTF8'),decode(k.token_hash,'hex'),'sha256'),'hex')
 from public.req_tasks t join public.req_notification_keys k on k.name='recipient_links' where t.id=p_id
$$;
revoke all on function public.req_share_token(uuid) from public,anon,authenticated,service_role;
-- Preserve current owner-authorization logic and existing exact function ACLs.
do $migration$
declare v text; old_list text; new_list text;
begin
 if (select md5(prosrc) from pg_proc where oid='public.req_owner(text,uuid,jsonb)'::regprocedure) not in ('4cc2bc0f5811e2186a50f7dc96ed0304','b16796a27768c6eed67d80d2c8f45755') then raise exception 'Unexpected req_owner preimage';end if;
 if (select md5(prosrc) from pg_proc where oid='public.req_token_id(text)'::regprocedure) not in ('1277ae9a48a7fe37c05de27607eb3e59','31d3faae676ec651e965c39497337ba8') then raise exception 'Unexpected req_token_id preimage';end if;
 v:=pg_get_functiondef('public.req_owner(text,uuid,jsonb)'::regprocedure);
 old_list:=$old$jsonb_build_object('id',t.id,'title',t.title,'recipient',t.recipient,'status',t.status,'updated_at',t.updated_at,'submitted_at',t.submitted_at,'version',t.version)$old$;
 new_list:='('||old_list||$new$||case when p_action='list_links' then jsonb_build_object('recipient_token',public.req_share_token(t.id),'expires_at',t.expires_at) else '{}'::jsonb end)$new$;
 if position(old_list in v)=0 then raise exception 'Owner list preimage missing';end if;
 v:=replace(v,$old$if p_action='list' then$old$,$new$if p_action in ('list','list_links') then$new$);
 v:=replace(v,old_list,new_list);
 v:=replace(v,$old$if p_action='get' then return public.req_view(p_id);end if;$old$,$new$if p_action='link' then return jsonb_build_object('id',p_id,'token',public.req_share_token(p_id));end if;
 if p_action='get' then return public.req_view(p_id);end if;$new$);
 v:=replace(v,$old$jsonb_build_object('request',public.req_view(v_task.id),'token',v_token)$old$,$new$jsonb_build_object('request',public.req_view(v_task.id),'token',public.req_share_token(v_task.id))$new$);
 v:=replace(v,$old$jsonb_build_object('request',public.req_view(p_id),'token',v_token)$old$,$new$jsonb_build_object('request',public.req_view(p_id),'token',public.req_share_token(p_id))$new$);
 execute v;
end $migration$;
create or replace function public.req_token_id(p_token text) returns uuid language sql stable security definer set search_path='' as $$
 select t.id from public.req_tasks t where p_token ~ '^[a-f0-9]{64}$'
 and (t.token_hash=encode(sha256(convert_to(p_token,'UTF8')),'hex') or p_token=public.req_share_token(t.id))
 and (t.expires_at is null or t.expires_at>now())
$$;
commit;
