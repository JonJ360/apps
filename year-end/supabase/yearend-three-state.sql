-- v1.1.0: add explicit in-process state; no changes to tables, data, grants or identity.
DO $migration$
DECLARE core text; wrapper text; expected text;
BEGIN
 core:=pg_get_functiondef('public.yec_api_core(text,text,jsonb)'::regprocedure);
 expected:=core;
 core:=replace(core,'v not in (''open'',''done'')','v not in (''open'',''in_progress'',''done'')');
 core:=replace(core,'when v=''done'' then ''Checked · complete'' else ''Unchecked · reopened'' end','when v=''done'' then ''Checked · complete'' when v=''in_progress'' then ''Checked · in process'' else ''Blank · not worked on'' end');
 IF core=expected OR position('v not in (''open'',''in_progress'',''done'')' in core)=0 OR position('Checked · in process' in core)=0 THEN RAISE EXCEPTION 'Unexpected API core definition; inspect before migration';END IF;
 EXECUTE core;
 wrapper:=pg_get_functiondef('public.yec_api(text,text,jsonb)'::regprocedure);
 expected:=wrapper;
 wrapper:=replace(wrapper,'initial not in (''open'',''done'',''na'')','initial not in (''open'',''in_progress'',''done'',''na'')');
 IF wrapper=expected THEN RAISE EXCEPTION 'Unexpected receipt wrapper definition';END IF;
 EXECUTE wrapper;
END $migration$;
NOTIFY pgrst,'reload schema';
