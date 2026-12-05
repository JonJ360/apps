-- Insurance Center v1: additive exact-owner register; no global defaults or existing ACL changes.
BEGIN;
SET LOCAL lock_timeout='5s'; SET LOCAL statement_timeout='60s';
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM auth.users WHERE id='b605d98f-498e-4a94-94cf-e055ed2b5fcc') THEN RAISE EXCEPTION 'Wrong owner/project'; END IF;
 IF to_regclass('public.ins_policies') IS NOT NULL THEN RAISE EXCEPTION 'Insurance already exists; reconcile migration ledger'; END IF;
END $$;
CREATE FUNCTION public.ins_is_owner() RETURNS boolean LANGUAGE sql STABLE SET search_path=pg_catalog AS $$SELECT auth.uid()='b605d98f-498e-4a94-94cf-e055ed2b5fcc'::uuid$$;
REVOKE ALL ON FUNCTION public.ins_is_owner() FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.ins_is_owner() TO authenticated;
DO $$ DECLARE k text;BEGIN
 FOREACH k IN ARRAY ARRAY['policies','policy_entities','documents','document_links','terms','requests','associations','company_reviews','entity_maps'] LOOP
 EXECUTE format('CREATE TABLE public.ins_%I(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),data jsonb NOT NULL CHECK(jsonb_typeof(data)=''object'' AND octet_length(data::text)<=262144),version integer NOT NULL DEFAULT 1 CHECK(version>0),archived boolean NOT NULL DEFAULT false,created_at timestamptz NOT NULL DEFAULT clock_timestamp(),updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),created_by uuid,updated_by uuid)',k);
 EXECUTE format('ALTER TABLE public.ins_%I ENABLE ROW LEVEL SECURITY',k);
 EXECUTE format('ALTER TABLE public.ins_%I FORCE ROW LEVEL SECURITY',k);
 EXECUTE format('REVOKE ALL ON public.ins_%I FROM PUBLIC,anon,authenticated,service_role',k);
 EXECUTE format('GRANT SELECT ON public.ins_%I TO anon,authenticated',k);
 EXECUTE format('CREATE POLICY ins_owner_read ON public.ins_%I FOR SELECT TO authenticated USING((SELECT public.ins_is_owner()))',k);
 END LOOP;
END $$;
ALTER TABLE public.ins_policy_entities ADD COLUMN policy_id uuid GENERATED ALWAYS AS ((data->>'policy_id')::uuid) STORED NOT NULL REFERENCES public.ins_policies(id),ADD COLUMN entity_id uuid GENERATED ALWAYS AS ((data->>'entity_id')::uuid) STORED NOT NULL REFERENCES public.cc_entities(id),ADD CONSTRAINT ins_policy_entity_unique UNIQUE(policy_id,entity_id);
ALTER TABLE public.ins_documents ADD COLUMN entity_id uuid GENERATED ALWAYS AS ((data->>'entity_id')::uuid) STORED NOT NULL REFERENCES public.cc_entities(id),ADD COLUMN cc_document_id uuid GENERATED ALWAYS AS (nullif(data->>'cc_document_id','')::uuid) STORED UNIQUE REFERENCES public.cc_documents(id),ADD COLUMN asset_document_id uuid GENERATED ALWAYS AS (nullif(data->>'asset_document_id','')::uuid) STORED UNIQUE REFERENCES public.asset_documents(id);
CREATE UNIQUE INDEX ins_object_path ON public.ins_documents((data->>'object_path')) WHERE data ? 'object_path';
ALTER TABLE public.ins_document_links ADD COLUMN policy_entity_id uuid GENERATED ALWAYS AS ((data->>'policy_entity_id')::uuid) STORED NOT NULL REFERENCES public.ins_policy_entities(id),ADD COLUMN document_id uuid GENERATED ALWAYS AS ((data->>'document_id')::uuid) STORED NOT NULL REFERENCES public.ins_documents(id),ADD CONSTRAINT ins_document_link_unique UNIQUE(policy_entity_id,document_id);
ALTER TABLE public.ins_terms ADD COLUMN policy_id uuid GENERATED ALWAYS AS ((data->>'policy_id')::uuid) STORED NOT NULL REFERENCES public.ins_policies(id),ADD COLUMN evidence_link_id uuid GENERATED ALWAYS AS ((data->>'evidence_link_id')::uuid) STORED NOT NULL REFERENCES public.ins_document_links(id);
ALTER TABLE public.ins_requests ADD COLUMN entity_id uuid GENERATED ALWAYS AS ((data->>'entity_id')::uuid) STORED NOT NULL REFERENCES public.cc_entities(id);
ALTER TABLE public.ins_company_reviews ADD COLUMN entity_id uuid GENERATED ALWAYS AS ((data->>'entity_id')::uuid) STORED NOT NULL UNIQUE REFERENCES public.cc_entities(id);
ALTER TABLE public.ins_associations ADD COLUMN policy_entity_id uuid GENERATED ALWAYS AS ((data->>'policy_entity_id')::uuid) STORED NOT NULL REFERENCES public.ins_policy_entities(id),ADD COLUMN evidence_link_id uuid GENERATED ALWAYS AS ((data->>'evidence_link_id')::uuid) STORED NOT NULL REFERENCES public.ins_document_links(id),ADD COLUMN asset_id uuid GENERATED ALWAYS AS (nullif(data->>'asset_id','')::uuid) STORED REFERENCES public.assets(id);
ALTER TABLE public.ins_entity_maps ADD COLUMN entity_id uuid GENERATED ALWAYS AS ((data->>'entity_id')::uuid) STORED NOT NULL REFERENCES public.cc_entities(id),ADD COLUMN evidence_document_id uuid GENERATED ALWAYS AS ((data->>'evidence_document_id')::uuid) STORED NOT NULL REFERENCES public.ins_documents(id);
CREATE UNIQUE INDEX ins_entity_map_literal ON public.ins_entity_maps((data->>'asset_entity'));
CREATE TABLE public.ins_activity(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),actor_id uuid,actor_role text NOT NULL,kind text NOT NULL,record_id uuid NOT NULL,action text NOT NULL,old_record jsonb,new_record jsonb);
ALTER TABLE public.ins_activity ENABLE ROW LEVEL SECURITY; ALTER TABLE public.ins_activity FORCE ROW LEVEL SECURITY;
REVOKE ALL ON public.ins_activity FROM PUBLIC,anon,authenticated,service_role;
REVOKE ALL ON SEQUENCE public.ins_activity_id_seq FROM PUBLIC,anon,authenticated,service_role;
GRANT SELECT ON public.ins_activity TO authenticated;
CREATE POLICY ins_owner_read ON public.ins_activity FOR SELECT TO authenticated USING((SELECT public.ins_is_owner()));
CREATE FUNCTION public.ins_save(p_kind text,p_id uuid,p_expected_version integer,p_data jsonb,p_archived boolean DEFAULT false) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE old jsonb; saved jsonb; v_id uuid:=coalesce(p_id,gen_random_uuid()); a uuid:=auth.uid(); doc public.ins_documents; pe public.ins_policy_entities; el public.ins_document_links; t text; origins integer;
BEGIN
 -- Administrative intake is explicit SQL-role fallback, never a forged owner JWT.
 IF a IS DISTINCT FROM 'b605d98f-498e-4a94-94cf-e055ed2b5fcc'::uuid AND NOT(a IS NULL AND session_user IN ('postgres','supabase_admin') AND current_setting('role') IN ('none','postgres')) THEN RAISE EXCEPTION 'Insurance owner only' USING ERRCODE='42501'; END IF;
 IF p_kind IS NULL OR NOT(p_kind=ANY(ARRAY['policies','policy_entities','documents','document_links','terms','requests','associations','company_reviews','entity_maps'])) THEN RAISE EXCEPTION 'Unknown insurance kind'; END IF;
 IF p_data IS NULL OR jsonb_typeof(p_data)<>'object' OR coalesce(length(btrim(p_data->>'source')),0)=0 OR octet_length(p_data::text)>262144 OR p_archived IS NULL THEN RAISE EXCEPTION 'Source required; invalid record';END IF;
 -- Serialize a deterministic key before row lookup, including concurrent first-create retries.
 PERFORM pg_advisory_xact_lock(hashtextextended('ins:'||p_kind||':'||v_id::text,0));
 EXECUTE format('SELECT to_jsonb(r) FROM public.%I r WHERE id=$1 FOR UPDATE','ins_'||p_kind) INTO old USING v_id;
 IF old IS NOT NULL AND old->'data'=p_data AND (old->>'archived')::boolean=p_archived THEN RETURN old; END IF;
 IF old IS NULL AND p_expected_version IS DISTINCT FROM 0 OR old IS NOT NULL AND (old->>'version')::integer IS DISTINCT FROM p_expected_version THEN RAISE EXCEPTION 'Record version changed; reload before editing' USING ERRCODE='40001'; END IF;
 IF old IS NOT NULL THEN
  FOREACH t IN ARRAY ARRAY['policy_id','entity_id','policy_entity_id','document_id','evidence_link_id','asset_id','evidence_document_id','asset_entity','entity_map_id'] LOOP
   IF (old->'data'->t) IS DISTINCT FROM (p_data->t) THEN RAISE EXCEPTION 'Identity/reference immutable; archive and create a new reviewed relationship';END IF;
  END LOOP;
 END IF;
 IF p_kind='policies' THEN
  IF coalesce(length(p_data->>'policy_type'),0)=0 OR coalesce(p_data->>'issuance','unknown') NOT IN ('unknown','issued documentary evidence','binder','quote','certificate only','card only','historical','identity held') THEN RAISE EXCEPTION 'Invalid policy; issuance is not in-force confirmation';END IF;
  IF nullif(p_data->>'starts_on','') IS NOT NULL THEN PERFORM (p_data->>'starts_on')::date;END IF;
  IF nullif(p_data->>'ends_on','') IS NOT NULL THEN PERFORM (p_data->>'ends_on')::date;END IF;
 ELSIF p_kind='policy_entities' THEN
  IF coalesce(length(p_data->>'named_insured'),0)=0 OR coalesce(p_data->>'role','') NOT IN ('named insured','additional named insured','certificate holder','documentary interest','identity held') THEN RAISE EXCEPTION 'Named insured wording and role required';END IF;
 ELSIF p_kind='documents' THEN
  origins:=(nullif(p_data->>'cc_document_id','') IS NOT NULL)::int+(nullif(p_data->>'asset_document_id','') IS NOT NULL)::int+(nullif(p_data->>'object_path','') IS NOT NULL)::int;
  IF origins<>1 OR coalesce(p_data->>'sha256','') !~ '^[a-f0-9]{64}$' OR coalesce(p_data->>'status','') NOT IN ('pending','ready') OR coalesce(length(p_data->>'title'),0)=0 THEN RAISE EXCEPTION 'Document requires exactly one origin, hash, title and status'; END IF;
  IF old IS NOT NULL AND ((old->'data')-ARRAY['status','notes']) IS DISTINCT FROM (p_data-ARRAY['status','notes']) THEN RAISE EXCEPTION 'Document original immutable; register a new version';END IF;
  IF p_data ? 'cc_document_id' AND NOT EXISTS(SELECT 1 FROM public.cc_documents d WHERE d.id=(p_data->>'cc_document_id')::uuid AND d.entity_id=(p_data->>'entity_id')::uuid AND d.data->>'sha256'=p_data->>'sha256' AND d.data->>'status'='ready') THEN RAISE EXCEPTION 'Document entity/hash reference mismatch';END IF;
  IF p_data ? 'asset_document_id' AND NOT EXISTS(SELECT 1 FROM public.asset_documents d JOIN public.assets a ON a.id=d.asset_id JOIN public.ins_entity_maps m ON m.data->>'asset_entity'=a.entity AND NOT m.archived WHERE d.id=(p_data->>'asset_document_id')::uuid AND d.sha256=p_data->>'sha256' AND m.entity_id=(p_data->>'entity_id')::uuid) THEN RAISE EXCEPTION 'Asset document hash/entity mapping invalid';END IF;
  IF p_data ? 'object_path' THEN
   IF p_data->>'status'='ready' AND (old IS NULL OR NOT EXISTS(SELECT 1 FROM storage.objects o WHERE o.bucket_id='insurance-private' AND o.name=p_data->>'object_path' AND (o.metadata->>'size')::bigint=(p_data->>'bytes')::bigint AND o.metadata->>'mimetype'='application/pdf')) THEN RAISE EXCEPTION 'Ready requires uploaded original metadata; verify bytes before finalization'; END IF;
   IF p_data->>'object_path' !~ '^b605d98f-498e-4a94-94cf-e055ed2b5fcc/[a-f0-9-]{36}/[a-f0-9]{64}\.pdf$' OR split_part(p_data->>'object_path','/',3)<>(p_data->>'sha256')||'.pdf' OR (p_data->>'mime') IS DISTINCT FROM 'application/pdf' OR coalesce((p_data->>'bytes')::bigint,0) NOT BETWEEN 1 AND 26214400 THEN RAISE EXCEPTION 'Invalid immutable upload path/type/bytes';END IF;
  END IF;
 ELSIF p_kind='document_links' THEN
  SELECT * INTO doc FROM public.ins_documents WHERE id=(p_data->>'document_id')::uuid;
  SELECT * INTO pe FROM public.ins_policy_entities WHERE id=(p_data->>'policy_entity_id')::uuid;
  IF doc.id IS NULL OR pe.id IS NULL OR doc.entity_id<>pe.entity_id OR doc.data->>'status'<>'ready' THEN RAISE EXCEPTION 'Evidence entity reference mismatch';END IF;
 ELSIF p_kind='terms' THEN
  SELECT * INTO el FROM public.ins_document_links WHERE id=(p_data->>'evidence_link_id')::uuid;
  IF el.id IS NULL OR NOT EXISTS(SELECT 1 FROM public.ins_policy_entities e WHERE e.id=el.policy_entity_id AND e.policy_id=(p_data->>'policy_id')::uuid) OR coalesce(length(p_data->>'wording'),0)=0 OR coalesce(p_data->>'kind','') NOT IN ('limit','deductible','premium','condition') THEN RAISE EXCEPTION 'Term requires same-policy evidence and literal wording';END IF;
 ELSIF p_kind='requests' THEN
  IF coalesce(length(p_data->>'title'),0)=0 OR coalesce(p_data->>'status','open') NOT IN ('open','in progress','complete','closed') THEN RAISE EXCEPTION 'Invalid request';END IF;
 ELSIF p_kind='entity_maps' THEN
  IF NOT EXISTS(SELECT 1 FROM public.ins_documents d JOIN public.cc_entities e ON e.id=d.entity_id WHERE d.id=(p_data->>'evidence_document_id')::uuid AND d.entity_id=(p_data->>'entity_id')::uuid AND d.data->>'status'='ready' AND e.data->>'legal_name'=p_data->>'legal_name_literal') OR coalesce(length(p_data->>'asset_entity'),0)=0 OR coalesce(length(p_data->>'reviewed_on'),0)=0 THEN RAISE EXCEPTION 'Entity map requires legal-entity evidence and dated review';END IF;
 ELSIF p_kind='associations' THEN
  SELECT * INTO pe FROM public.ins_policy_entities WHERE id=(p_data->>'policy_entity_id')::uuid;
  SELECT * INTO el FROM public.ins_document_links WHERE id=(p_data->>'evidence_link_id')::uuid;
  IF pe.id IS NULL OR el.policy_entity_id IS DISTINCT FROM pe.id OR coalesce(p_data->>'legal_entity_verified','false')<>'true' THEN RAISE EXCEPTION 'Association requires exact entity evidence';END IF;
  IF p_data ? 'asset_id' AND NOT EXISTS(SELECT 1 FROM public.assets a JOIN public.ins_entity_maps m ON m.data->>'asset_entity'=a.entity AND NOT m.archived WHERE a.id=(p_data->>'asset_id')::uuid AND a.vin=p_data->>'identifier' AND a.vin ~ '^[A-HJ-NPR-Z0-9]{17}$' AND m.entity_id=pe.entity_id AND m.id=(p_data->>'entity_map_id')::uuid) THEN RAISE EXCEPTION 'VIN/entity association invalid';END IF;
  IF NOT(p_data ? 'asset_id') AND coalesce(length(p_data->>'location'),0)=0 THEN RAISE EXCEPTION 'Location evidence requires literal location';END IF;
 END IF;
 IF old IS NULL THEN
  EXECUTE format('INSERT INTO public.%I(id,data,archived,created_by,updated_by) VALUES($1,$2,$3,$4,$4) RETURNING to_jsonb(%I.*)','ins_'||p_kind,'ins_'||p_kind) INTO saved USING v_id,p_data,p_archived,a;
 ELSE
  EXECUTE format('UPDATE public.%I SET data=$1,archived=$2,version=version+1,updated_at=clock_timestamp(),updated_by=$3 WHERE id=$4 RETURNING to_jsonb(%I.*)','ins_'||p_kind,'ins_'||p_kind) INTO saved USING p_data,p_archived,a,v_id;
 END IF;
 INSERT INTO public.ins_activity(actor_id,actor_role,kind,record_id,action,old_record,new_record) VALUES(a,CASE WHEN a IS NULL THEN session_user ELSE 'authenticated' END,p_kind,v_id,CASE WHEN old IS NULL THEN 'created' WHEN p_archived THEN 'archived' ELSE 'updated' END,old,saved);
 RETURN saved;
END $$;
REVOKE ALL ON FUNCTION public.ins_save(text,uuid,integer,jsonb,boolean) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.ins_save(text,uuid,integer,jsonb,boolean) TO authenticated;
INSERT INTO storage.buckets(id,name,public,file_size_limit,allowed_mime_types) VALUES('insurance-private','insurance-private',false,26214400,ARRAY['application/pdf']);
CREATE POLICY ins_read ON storage.objects FOR SELECT TO authenticated USING(bucket_id='insurance-private' AND (SELECT public.ins_is_owner()) AND EXISTS(SELECT 1 FROM public.ins_documents d WHERE d.data->>'object_path'=name));
CREATE POLICY ins_insert ON storage.objects FOR INSERT TO authenticated WITH CHECK(bucket_id='insurance-private' AND (SELECT public.ins_is_owner()) AND EXISTS(SELECT 1 FROM public.ins_documents d WHERE d.data->>'object_path'=name AND d.data->>'status'='pending' AND NOT d.archived));
CREATE POLICY ins_guard_read ON storage.objects AS RESTRICTIVE FOR SELECT TO anon,authenticated USING(bucket_id<>'insurance-private' OR (auth.uid()='b605d98f-498e-4a94-94cf-e055ed2b5fcc'::uuid AND EXISTS(SELECT 1 FROM public.ins_documents d WHERE d.data->>'object_path'=name)));
CREATE POLICY ins_guard_insert ON storage.objects AS RESTRICTIVE FOR INSERT TO anon,authenticated WITH CHECK(bucket_id<>'insurance-private' OR (auth.uid()='b605d98f-498e-4a94-94cf-e055ed2b5fcc'::uuid AND EXISTS(SELECT 1 FROM public.ins_documents d WHERE d.data->>'object_path'=name AND d.data->>'status'='pending' AND NOT d.archived)));
CREATE POLICY ins_guard_update ON storage.objects AS RESTRICTIVE FOR UPDATE TO public USING(bucket_id<>'insurance-private') WITH CHECK(bucket_id<>'insurance-private');
CREATE POLICY ins_guard_delete ON storage.objects AS RESTRICTIVE FOR DELETE TO public USING(bucket_id<>'insurance-private');
COMMIT;
