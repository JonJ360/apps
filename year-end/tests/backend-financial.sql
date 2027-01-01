-- Production contract verification: all synthetic session/review writes roll back.
-- This is not a real-owner browser sign-in attestation.
begin;
set local statement_timeout='15s';
select set_config('yec.financial_test_token',encode(extensions.gen_random_bytes(32),'hex'),true);
insert into public.yec_sessions(token_hash,username,expires_at) values(encode(extensions.digest(current_setting('yec.financial_test_token'),'sha256'),'hex'),'JONJ',now()+interval '5 minutes');
set local role anon;
do $$
declare s jsonb;next_s jsonb;co jsonb;rw jsonb;req jsonb;counted integer:=0;tok text:=current_setting('yec.financial_test_token');
begin
 begin perform public.yec_financial_api('snapshot','', '{}');raise exception 'Anonymous access unexpectedly accepted';exception when sqlstate '28000' then counted:=counted+1;end;
 s:=public.yec_financial_api('snapshot',tok,'{}');
 if jsonb_array_length(s->'companies')<>25 then raise exception 'Expected all25 current documents';end if;counted:=counted+1;
 for co in select value from jsonb_array_elements(s->'companies') loop
  next_s:=public.yec_financial_api('snapshot',tok,jsonb_build_object('company_id',co->>'company_id'));
  if next_s#>>'{document,company_id}'<>co->>'company_id' or next_s#>>'{document,year}'<>'2026' then raise exception 'Wrong company/year source';end if;
  if jsonb_array_length(next_s->'reviews')<>jsonb_array_length(next_s#>'{document,accounts}') then raise exception 'Incomplete review account state';end if;
  if exists(select 1 from jsonb_array_elements(next_s->'reviews') r where (r->>'effective_reviewed')::boolean) then raise exception 'Unexpected initially seeded review';end if;
  counted:=counted+1;
 end loop;
 s:=public.yec_financial_api('snapshot',tok,'{"company_id":"4"}');
 select value into rw from jsonb_array_elements(s#>'{document,balance}') x where (x->>'reviewable')::boolean and not exists(select 1 from jsonb_array_elements(s#>'{document,accounts}') a where (x->'accounts') ? (a->>'key') and a->>'required_task'='G') limit 1;
 if rw is null then raise exception 'No live-source reviewable test row';end if;
 req:=jsonb_build_object('company_id','4','document_id',s->>'document_id','row_id',rw->>'id','reviewed',true,'expected_revision',(s->>'revision')::bigint,'request_id',gen_random_uuid());
 next_s:=public.yec_financial_api('review',tok,req);
 if not exists(select 1 from jsonb_array_elements(next_s->'reviews') r where (rw->'accounts') ? (r->>'account_key') and (r->>'effective_reviewed')::boolean) then raise exception 'Live API review failed';end if;counted:=counted+1;
 if public.yec_financial_api('review',tok,req)<>next_s then raise exception 'Exact retry not idempotent';end if;counted:=counted+1;
 begin perform public.yec_financial_api('review',tok,req||jsonb_build_object('request_id',gen_random_uuid(),'reviewed',false));raise exception 'Stale CAS unexpectedly accepted';exception when serialization_failure then counted:=counted+1;end;
 perform set_config('yec.financial_test_result',jsonb_build_object('passed',counted,'scope','rollback-isolated actual25 sources; synthetic session; no durable reviews')::text,true);
end $$;
reset role;
do $$
declare s jsonb;fresh jsonb;rw jsonb;req jsonb;tok text:=current_setting('yec.financial_test_token');original public.yec_workspaces;v integer;
begin
 select * into original from public.yec_workspaces where year=2026;
 s:=public.yec_financial_api('snapshot',tok,'{"company_id":"30"}');
 v:=(s->>'task_g_version')::integer;
 select value into rw from jsonb_array_elements(s#>'{document,balance}') x where (x->>'reviewable')::boolean and exists(select 1 from jsonb_array_elements(s#>'{document,accounts}') a where (x->'accounts') ? (a->>'key') and a->>'required_task'='G') limit 1;
 if rw is null then raise exception 'No verified live capital backing row for isolated CAS test';end if;
 req:=jsonb_build_object('company_id','30','document_id',s->>'document_id','row_id',rw->>'id','reviewed',true,'task_key','G','expected_task_version',v,'evidence','Synthetic rollback-only evidence for stale-task regression','expected_revision',(s->>'revision')::bigint,'request_id',gen_random_uuid());
 update public.yec_workspaces set overrides=jsonb_set(overrides,'{30:G}','"open"'),versions=jsonb_set(versions,'{30:G}',to_jsonb(v+1)) where year=2026;
 update public.yec_workspaces set overrides=jsonb_set(overrides,'{30:G}','"done"'),versions=jsonb_set(versions,'{30:G}',to_jsonb(v+2)) where year=2026;
 begin perform public.yec_financial_api('review',tok,req);raise exception 'Stale evidence accepted after done/reopen/done';exception when serialization_failure then null;end;
 fresh:=public.yec_financial_api('snapshot',tok,'{"company_id":"30"}');
 if (fresh->>'task_g_version')::integer<>v+2 then raise exception 'Snapshot omitted current G-task version';end if;
 perform public.yec_financial_api('review',tok,req||jsonb_build_object('expected_task_version',v+2,'request_id',gen_random_uuid(),'evidence','Synthetic rollback-only NEW source evidence rechecked after task changed'));
 update public.yec_workspaces set overrides=original.overrides,versions=original.versions where year=2026;
 perform set_config('yec.financial_test_result',(current_setting('yec.financial_test_result')::jsonb||jsonb_build_object('passed',33,'task_cas','stale done/reopen/done evidence rejected40001; fresh task-version evidence accepted'))::text,true);
end $$;
select current_setting('yec.financial_test_result')::jsonb as results;
rollback;
