-- All verification changes are inside a transaction that is rolled back.
BEGIN;
CREATE TEMP TABLE yec_test_results(name text,result text);
DO $test$
DECLARE tok text:=encode(extensions.gen_random_bytes(24),'hex');u text:='VERIFY_'||upper(substr(encode(extensions.gen_random_bytes(8),'hex'),1,12));p jsonb;s jsonb;rid uuid;v integer;orig text;n integer;failed boolean;k text;
BEGIN
 INSERT INTO public.yec_users(username,password_hash) VALUES(u,'verification transaction only; no login');
 INSERT INTO public.yec_sessions(token_hash,username) VALUES(encode(extensions.digest(tok,'sha256'),'hex'),u);
 SELECT coalesce((versions->>'4:F')::int,0),coalesce(overrides->>'4:F',(select r.value#>>'{cells,F}' from jsonb_array_elements(source#>'{years,2026,companies}') r where r.value->>'id'='4')) INTO v,orig FROM public.yec_workspaces WHERE year=2026;
 rid:=extensions.gen_random_uuid();p:=jsonb_build_object('row','4','col','F','value','in_progress','expected_version',v,'request_id',rid);
 s:=public.yec_api('set',tok,p);IF s#>>'{state,overrides,4:F}'<>'in_progress' THEN RAISE EXCEPTION 'in_progress not saved';END IF;
 INSERT INTO yec_test_results VALUES('accept and save orange state','PASS');
 IF NOT EXISTS(select 1 from public.yec_events where request_id=rid and after_value='in_progress' and action='Checked · in process') THEN RAISE EXCEPTION 'Missing audit';END IF;
 INSERT INTO yec_test_results VALUES('specific in-process audit event','PASS');
 SELECT count(*) INTO n FROM public.yec_events WHERE request_id=rid;
 s:=public.yec_api('set',tok,p);IF (select count(*) from public.yec_events where request_id=rid)<>n THEN RAISE EXCEPTION 'Duplicate event';END IF;
 INSERT INTO yec_test_results VALUES('identical request id retry does not duplicate','PASS');
 failed:=false;BEGIN perform public.yec_api('set',tok,p||jsonb_build_object('value','done'));EXCEPTION WHEN OTHERS THEN failed:=true;END;IF NOT failed THEN RAISE EXCEPTION 'Changed replay accepted';END IF;
 INSERT INTO yec_test_results VALUES('reject changed payload at same request id','PASS');
 failed:=false;BEGIN perform public.yec_api('set',tok,p||jsonb_build_object('request_id',extensions.gen_random_uuid(),'value','done'));EXCEPTION WHEN serialization_failure THEN failed:=true;END;IF NOT failed THEN RAISE EXCEPTION 'Stale CAS accepted';END IF;
 INSERT INTO yec_test_results VALUES('stale version rejected','PASS');
 v:=v+1;
 p:=jsonb_build_object('row','4','col','F','value','in_progress','expected_version',v,'request_id',extensions.gen_random_uuid());s:=public.yec_api('set',tok,p);
 IF (s#>>'{state,versions,4:F}')::int<>v OR NOT EXISTS(select 1 from public.yec_receipts where request_id=(p->>'request_id')::uuid) THEN RAISE EXCEPTION 'No-op receipt/version';END IF;
 INSERT INTO yec_test_results VALUES('orange no-op receipt without version increment','PASS');
 FOREACH k IN ARRAY array['done','open','in_progress'] LOOP
  p:=jsonb_build_object('row','4','col','F','value',k,'expected_version',v,'request_id',extensions.gen_random_uuid());s:=public.yec_api('set',tok,p);v:=v+1;
  IF s#>>'{state,overrides,4:F}'<>k OR (s#>>'{state,versions,4:F}')::int<>v THEN RAISE EXCEPTION 'Roundtrip % failed',k;END IF;
 END LOOP;
 INSERT INTO yec_test_results VALUES('green blank orange roundtrip and versions','PASS');
 s:=public.yec_api('snapshot',tok,'{}');IF s#>>'{state,overrides,4:F}'<>'in_progress' THEN RAISE EXCEPTION 'Snapshot lost orange';END IF;
 INSERT INTO yec_test_results VALUES('snapshot persists in-process value','PASS');
 failed:=false;BEGIN perform public.yec_api('set',tok,p||jsonb_build_object('value','invalid','expected_version',v,'request_id',extensions.gen_random_uuid()));EXCEPTION WHEN OTHERS THEN failed:=true;END;IF NOT failed THEN RAISE EXCEPTION 'Invalid state accepted';END IF;
 INSERT INTO yec_test_results VALUES('reject unknown state','PASS');
 failed:=false;BEGIN perform public.yec_api('set',tok,jsonb_build_object('row','18','col','F','value','in_progress','expected_version',0,'request_id',extensions.gen_random_uuid()));EXCEPTION WHEN OTHERS THEN failed:=true;END;IF NOT failed THEN RAISE EXCEPTION 'N/A changed';END IF;
 INSERT INTO yec_test_results VALUES('N/A remains immutable','PASS');
 failed:=false;BEGIN perform public.yec_api('snapshot',null,'{}');EXCEPTION WHEN invalid_authorization_specification THEN failed:=true;END;IF NOT failed THEN RAISE EXCEPTION 'Anonymous snapshot accepted';END IF;
 INSERT INTO yec_test_results VALUES('missing session denied','PASS');
 IF has_function_privilege('anon','public.yec_api_core(text,text,jsonb)','EXECUTE') OR NOT has_function_privilege('anon','public.yec_api(text,text,jsonb)','EXECUTE') OR has_table_privilege('anon','public.yec_workspaces','SELECT') THEN RAISE EXCEPTION 'Permission regression';END IF;
 INSERT INTO yec_test_results VALUES('API/core/table grants preserved','PASS');
END $test$;
SELECT jsonb_agg(to_jsonb(t)) results,count(*) passed FROM yec_test_results t;
ROLLBACK;
