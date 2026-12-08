# src/migration — Lakebase data migration runbook

**`migrate_lakebase.ipynb`** copies table **data** from one Lakebase (Postgres) database
to another — any project to any project, same workspace or cross-workspace. It never
creates or alters schema (the destination must already have the same tables), never
touches migration-history tables (`alembic_version`, `flyway_schema_history`, …), and
verifies every table by checksum before committing.

## How to use

1. Create the destination schema once (deploy the app / bundle, or run your schema
   SQL — e.g. `dest_schema.sql` for the gws test).
2. Fill the widgets at the top of the notebook (hosts, users, passwords), then
   **Run all**.
3. Review the copy-order table from Step 1; Step 2 then copies, verifies, and commits.

`replace_existing_data = no` (default) stops if the destination already has rows;
set it to `yes` to truncate and replace them.

Passwords: a Lakebase role password, or an OAuth token (valid ~1 hour), or type
`secret:<scope>/<key>` to read it from a secret scope so it never appears in the
notebook.

## Safety

- The whole copy runs in ONE transaction — if anything is wrong, everything is undone
  and the destination is left unchanged.
- The source connection is read-only.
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

Both sides are plain connection widgets (host / port / database / user / password) —
fill each side with its own endpoint details. For a remote workspace use a password
role created in that workspace's Lakebase, and reference its stored password with
`secret:<scope>/<key>`.
