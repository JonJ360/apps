-- Additive exact-owner bridge. Existing passwords, failures and APIs stay unchanged.
create or replace function public.yec_shared_login()
returns jsonb language plpgsql security definer set search_path='' set statement_timeout='10s' as $$
declare
 session_token text;
 session_expires timestamptz := now()+interval '7 days';
begin
 if auth.uid() is distinct from 'b605d98f-498e-4a94-94cf-e055ed2b5fcc'::uuid then
  raise exception 'Shared sign-in is not authorized.' using errcode='42501';
 end if;
 -- Verify the current auth row, not JWT email claims or browser cache.
 perform 1 from auth.users u
 where u.id=auth.uid() and u.email='jonj@360-llc.com'
 and u.email_confirmed_at is not null and (u.banned_until is null or u.banned_until<=now())
 for share;
 if not found then raise exception 'Shared sign-in is not authorized.' using errcode='42501'; end if;
 -- Legacy password throttling cannot deny a separately verified 360 identity.
 -- Auth bans and exact-owner checks above remain authoritative.
 perform 1 from public.yec_users u where u.username='JONJ' for share;
 if not found then raise exception 'Shared sign-in is not authorized.' using errcode='42501'; end if;
 session_token:=pg_catalog.encode(extensions.gen_random_bytes(32),'hex');
 insert into public.yec_sessions(token_hash,username,expires_at)
 values(pg_catalog.encode(extensions.digest(session_token,'sha256'),'hex'),'JONJ',session_expires);
 return pg_catalog.jsonb_build_object('token',session_token,'user','JONJ','expires_at',session_expires);
end $$;
revoke all on function public.yec_shared_login() from public,anon,authenticated,service_role;
grant execute on function public.yec_shared_login() to authenticated;
comment on function public.yec_shared_login() is 'Verified exact 360 owner only; issues existing JONJ opaque session without changing account credentials or failures.';
notify pgrst,'reload schema';
