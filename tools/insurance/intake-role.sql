-- Insurance-only machine uploader. No authority on Corporate, Assets or business mutation.
BEGIN;
SET LOCAL lock_timeout='5s'; SET LOCAL statement_timeout='60s';
CREATE ROLE insurance_document_ingest NOLOGIN NOINHERIT NOBYPASSRLS;
GRANT insurance_document_ingest TO authenticator;
GRANT USAGE ON SCHEMA public,storage TO insurance_document_ingest;
GRANT SELECT ON public.ins_documents TO insurance_document_ingest;
CREATE POLICY ins_intake_read ON public.ins_documents FOR SELECT TO insurance_document_ingest USING(data ? 'object_path');
GRANT SELECT,INSERT ON storage.objects TO insurance_document_ingest;
-- No UPDATE/DELETE privilege; universal immutable guards remain unchanged.
CREATE POLICY ins_intake_object_read ON storage.objects FOR SELECT TO insurance_document_ingest USING(bucket_id='insurance-private' AND EXISTS(SELECT 1 FROM public.ins_documents d WHERE d.data->>'object_path'=name));
CREATE POLICY ins_intake_object_insert ON storage.objects FOR INSERT TO insurance_document_ingest WITH CHECK(bucket_id='insurance-private' AND EXISTS(SELECT 1 FROM public.ins_documents d WHERE d.data->>'object_path'=name AND d.data->>'status'='pending' AND NOT d.archived));
COMMIT;
