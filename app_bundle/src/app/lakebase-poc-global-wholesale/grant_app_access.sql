-- grant_app_access.sql
--
-- Run ONCE after the app is deployed and its Lakebase resource is
-- attached, from a notebook or editor connected to the same Lakebase
-- database (as the user who created/seeded the project).
--
-- Why this is needed: attaching the Lakebase resource gives the app's
-- service principal CONNECT + CREATE on the database, but its Postgres
-- role does NOT inherit access to EXISTING schemas. Our seeded tables
-- live in the `public` schema, owned by the seeding user - so the app's
-- role needs explicit grants to read and write them.
--
-- The app's Postgres role name is the app's service principal client ID
-- (from `apps get <app-name>`, field service_principal_client_id) - the
-- raw UUID, with NO prefix. (The "dbrx-apps-<uuid>" form seen in the
-- Lakebase role listing is only the control-plane resource name, NOT
-- the Postgres role.) Verified via: SELECT rolname FROM pg_roles;
-- For this POC app the Postgres role is:
--   69265454-9ca1-47c7-9cea-75011447b1ba

GRANT USAGE ON SCHEMA public TO "69265454-9ca1-47c7-9cea-75011447b1ba";

-- Read access for the ERP Dashboard tab. Re-run this block after any
-- Alembic migration that adds tables, so new tables are covered too.
GRANT SELECT ON ALL TABLES IN SCHEMA public TO "69265454-9ca1-47c7-9cea-75011447b1ba";

-- Write access for the Deal Scenarios write-back test
GRANT INSERT ON TABLE deal_scenarios TO "69265454-9ca1-47c7-9cea-75011447b1ba";
GRANT INSERT ON TABLE audit_logs TO "69265454-9ca1-47c7-9cea-75011447b1ba";
