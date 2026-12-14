-- Fresh project: the API works on the `rh` schema (SUPABASE_SCHEMA=rh) with the service_role key only.
-- 1) Only service_role can read and write rh (the browser never talks to Supabase directly, so anon and
--    authenticated get nothing). 2) Expose rh to the Data API (PostgREST) next to public.
-- Run last, after every other migration. Safe to run again.
CREATE SCHEMA IF NOT EXISTS rh;

GRANT USAGE ON SCHEMA rh TO service_role;
GRANT ALL ON ALL TABLES    IN SCHEMA rh TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA rh TO service_role;
GRANT ALL ON ALL FUNCTIONS IN SCHEMA rh TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA rh GRANT ALL ON TABLES    TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA rh GRANT ALL ON SEQUENCES TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA rh GRANT ALL ON FUNCTIONS TO service_role;

REVOKE ALL ON SCHEMA rh FROM anon, authenticated;
REVOKE ALL ON ALL TABLES IN SCHEMA rh FROM anon, authenticated;

ALTER ROLE authenticator SET pgrst.db_schemas = 'public, graphql_public, rh';
NOTIFY pgrst, 'reload config';
NOTIFY pgrst, 'reload schema';
