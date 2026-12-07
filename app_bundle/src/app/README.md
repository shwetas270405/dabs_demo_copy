# src/app — drop-in app folder

This directory is where your app's source code lives. The app resource
(`resources/app/lakebase_app.app.yml`) points at this folder, and the **entire
directory — all files and subfolders, however complex — is packaged and
deployed** with the bundle. Drop your app's code in here and you are done.

## What your app folder must contain

1. **`app.yaml`** (already here as a template) — defines the start `command:`
   and `env:`. Keep the `LAKEBASE_ENDPOINT` variable with `valueFrom: postgres`;
   it is the one Lakebase connection variable the platform does not inject
   automatically.
2. **A dependency file** — `requirements.txt` for Python apps or `package.json`
   for Node apps, so the build can install what your app needs.
3. Your app code — any layout, any nesting.

Keep build artifacts OUT of this folder: `node_modules/`, `__pycache__/`,
`.env`, virtual environments, large data files. They bloat the deployment and
`.env` files must never be committed.

## How to connect to Lakebase from your app code

At deploy time the platform injects `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`
(the app service principal's client ID, which is also its Postgres role),
`PGSSLMODE` and `PGAPPNAME`. Mint a short-lived OAuth token per connection
(tokens expire after ~1 hour) with the Databricks SDK:

```python
import os
import psycopg
from databricks.sdk import WorkspaceClient

def get_connection():
    w = WorkspaceClient()  # pre-authenticated in the app runtime
    cred = w.postgres.generate_database_credential(
        endpoint=os.environ["LAKEBASE_ENDPOINT"]
    )
    return psycopg.connect(
        host=os.environ["PGHOST"],
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        port=os.environ.get("PGPORT", 5432),
        password=cred.token,
        sslmode="require",
    )
```

Python apps need `databricks-sdk>=0.118.0` and `psycopg[binary,pool]>=3.1.0`
in `requirements.txt`.

## Schema ownership — deploy before you develop locally

The app's service principal can create new schemas but **cannot access existing
ones (including `public`)** — it must create its own schema to own it. So:

1. **Deploy the app first** (`bundle deploy`) — the SP runs your startup DDL and
   owns the schema.
2. Only then develop locally against it.

Gate schema initialization so it runs only under the deployed app, not under a
local developer's credentials:

```python
if (os.environ.get("DATABRICKS_CLIENT_ID")
        and os.environ["PGUSER"] == os.environ["DATABRICKS_CLIENT_ID"]):
    # startup DDL: CREATE SCHEMA IF NOT EXISTS app_data; CREATE TABLE IF NOT EXISTS ...
```

If you skip this and run locally first, the schema ends up owned by your user
and the app gets `permission denied` after deploy.

## Importing an app that already exists in the workspace

If your app is already deployed, you can import its config and source into this
bundle instead of copying files by hand:

```bash
databricks bundle generate app --existing-app-name <existing-app-name> \
  --source-dir src/app --config-dir resources/app
```

## Docs

* Apps + Lakebase: https://docs.databricks.com/aws/en/dev-tools/databricks-apps/lakebase/
* Lakebase DABs setup: https://docs.databricks.com/aws/en/oltp/projects/dabs-typical-project/
