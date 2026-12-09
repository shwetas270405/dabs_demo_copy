# src/migration — Lakebase data migration runbook

**`migrate_lakebase.ipynb`** copies table **data** from one Lakebase (Postgres) database
to another — any project to any project, same workspace or cross-workspace. It never
creates or alters schema (the destination must already have the same tables), never
touches migration-history tables (`alembic_version`, `flyway_schema_history`, …), and
verifies every table by checksum before committing.

## How to use

1. Create the destination schema once (deploy the app / bundle, or run your schema
   SQL — e.g. `dest_schema.sql` for the gws test).
2. Fill the widgets at the top of the notebook (endpoints and password mode — `mint`
   / `sp:` so nothing is pasted), then **Run all**. First time? Set `dry_run = yes`:
   the notebook shows the plan (tables, row counts, copy order) and stops without
   copying anything.
3. Review the copy-order table from Step 1; Step 2 then copies, verifies, and commits.

`replace_existing_data = no` (default) stops if the destination already has rows;
set it to `yes` to truncate and replace them. Connections close at the end of a run
(Step 2 or a dry run) — to run again, start from the Connect cell or just Run all.

Step 1 also refuses to start if tables outside the copy have foreign keys pointing
at the copied tables (they would block the truncate), warns if the destination tables
have user triggers (they fire during the copy), and counts partitioned tables once —
their partitions come along.

## Passwords and tokens

Each password box (`src_password` / `dst_password`) takes one of four values — same options for both sides:

| Type this | What happens |
| --- | --- |
| `mint` | A fresh token is created in **this** workspace. Needs `*_endpoint`; host and user fill in automatically. |
| `sp:<scope>/<client-id key>/<secret key>` | For a **different** workspace: a service principal there creates a fresh token on every run. Needs `*_endpoint` and `*_workspace_host`. |
| `secret:<scope>/<key>` | Reads a password from a secret scope. |
| the password itself | Only if `allow_raw_password = yes`. Widget values are visible in plain text, so prefer the three options above. |

Tokens are created at connect time and checked only at login — the notebook logs in once
per side, so even a long copy is fine on a 1-hour token, and nothing is ever pasted or
stored.

One-time setup for `sp:` in the other workspace:

1. Create a service principal there and generate an OAuth secret (client id + secret).
2. As that project's owner, give the SP a Postgres role — the role name is the SP's **client id**, not its display name:

   ```sql
   CREATE EXTENSION IF NOT EXISTS databricks_auth;
   SELECT databricks_create_role('<client-id>', 'SERVICE_PRINCIPAL');
   GRANT USAGE ON SCHEMA public TO "<client-id>";
   GRANT SELECT, INSERT, UPDATE, TRUNCATE ON ALL TABLES IN SCHEMA public TO "<client-id>";
   GRANT SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO "<client-id>";
   ```

   Prefer listing the specific tables — `ALL TABLES IN SCHEMA public` also covers
   Databricks' platform tables (`databricks_*`), which the SP has no business writing.

3. Store the client id and secret as two keys in a secret scope in THIS workspace, then
   fill that side's password box with `sp:<scope>/<client-id key>/<secret key>`.

## Safety

- The whole copy runs in ONE transaction — if anything is wrong, everything is undone
  and the destination is left unchanged.
- The source connection is read-only.
- Data only: views, functions, grants/roles and extensions are not copied; one schema per run.
- No backup branch is created automatically: before `replace_existing_data = yes` on a
  populated destination, create a backup branch in the Lakebase UI. To recover, point
  the endpoint at that branch.

## Choosing a method

| Method | Use when |
| --- | --- |
| This notebook (row-COPY over psycopg) | Repeatable data refresh between deployed environments; works in any direction and cross-workspace |
| `pg_dump` / `pg_restore` | One-time move (the canonical Postgres tooling — see runbook below) |
| Logical replication | Cross-region **continuous** sync — set up streaming instead of copying; consult Databricks docs before using |

### pg_dump runbook (one-time move)

```bash
# from a machine with network access to both endpoints
pg_dump -h <source-endpoint> -U <user> -d <db> -Fc -f source.dump
pg_restore -h <dest-endpoint> -U <user> -d <db> --clean --if-exists source.dump
```

Dumping a credential: `databricks postgres generate-database-credential` (CLI) or the
SDK's `w.postgres.generate_database_credential()`.

## Cross-workspace

Fill each side with its own endpoint details. For a remote workspace either use a
password role created in that workspace's Lakebase and reference its stored password
with `secret:<scope>/<key>`, or — when that workspace has no password roles — use `sp:`
(see Passwords and tokens): a service principal there plus two secret-scope keys here,
and the notebook mints a fresh token for that side on every run.
