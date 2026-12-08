# app_bundle — Databricks App + Lakebase template

A reusable [Declarative Automation Bundle](https://docs.databricks.com/aws/en/dev-tools/bundles/reference) template for a **Databricks App backed by a Lakebase (serverless Postgres) database**, following the [typical Lakebase project setup with Declarative Automation Bundles](https://docs.databricks.com/aws/en/oltp/projects/dabs-typical-project/). The pristine template passes `bundle validate --strict` as-is.

## Getting Started

To deploy and manage this bundle, follow these steps:

### 1. Deployment

- Click the **deployment rocket** 🚀 in the left sidebar to open the **Deployments** panel, then click **Deploy**.

### 2. Running Jobs & Pipelines

- To run a deployed job or pipeline, hover over the resource in the **Deployments** panel and click the **Run** button.

### 3. Managing Resources

- Use the **Add** dropdown to add resources to the bundle.
- Click **Schedule** on a notebook within the bundle to create a **job definition** that schedules the notebook.

## Fill-in checklist (make it yours)

Everything ships with obviously-fake `my-...` defaults so the template validates untouched. Nothing is tied to a workspace or environment — the rest auto-resolves (see the note after the table). The one personal value is `prod_root_user`, which pins the single stable prod state location; set it to your team's chosen owner. Change these before real use:

| Where | What | Default |
| --- | --- | --- |
| `databricks.yml` → `bundle.name` | Bundle name | `app_bundle` |
| `databricks.yml` → `variables.project_id` | Base Lakebase project ID — dev/prod auto-suffix `-dev`/`-prod` via `${bundle.target}` | `my-lakebase-project` |
| `databricks.yml` → `variables.app_name` | Base app name (dev gets `-<user>`, prod gets `-prod`) | `my-app` |
| `databricks.yml` → `variables.prod_root_user` | User whose home folder holds the single stable prod copy | `shweta.sethuraman@gmail.com` — set your own |
| `src/app/` | Your app's source code, `app.yaml` start command, dependency file | placeholder |

Variables can also be overridden per target, in `.databricks/bundle/<target>/variables.json`, or at deploy time with `--var`.

### What auto-resolves

* **No `host` is set** — each target deploys to whatever workspace you deploy the bundle from (the Deployments panel, or the CLI's default profile). No CLI flags needed.
* **Dev state** lives under the deploying user's home: `/Users/<you>/.bundle/${bundle.name}/dev`.
* **Prod state** lives under `variables.prod_root_user` (stable, one copy — the linter requires an explicit prod `root_path`).
* **Prod runs as the deploying user** (`${workspace.current_user.userName}`); pin a service principal in the `prod` target for a fixed identity.
* **Per-environment names derive from `${bundle.target}`** — adding a `staging` target needs no new values.

## What this template contains

```text
app_bundle/
├── databricks.yml                                # Bundle name, variables, dev/prod targets
├── resources/
│   ├── lakebase/                                 # The data plane (one resource per file,
│   │   ├── README.md                             #   named <key>.<postgres_type>.yml)
│   │   ├── lakebase_project.postgres_project.yml   # The project — top-level container (+ optional UC blocks)
│   │   ├── production_branch.postgres_branch.yml   # Protected `production` branch
│   │   ├── primary_endpoint.postgres_endpoint.yml   # `primary` read-write endpoint (autoscaling)
│   │   ├── app_role.postgres_role.yml            # Dedicated app role
│   │   └── app_database.postgres_database.yml    # App database owned by that role
│   └── app/
│       ├── README.md                            # One line per file
│       └── webapp.app.yml                        # Databricks App wired to the Lakebase database
├── src/app/                                      # DROP-IN APP FOLDER — put your app's code here
│   ├── README.md                                 # What to drop in, connection pattern, deploy order
│   └── app.yaml                                  # Start command + LAKEBASE_ENDPOINT env template
└── src/migration/                                 # Runbook for moving DATA between Lakebase databases
    ├── README.md                                  # How to use the notebook, method survey, pg_dump runbook
    ├── migrate_lakebase.ipynb                     # Widget-driven data-only copy notebook (mint, copy, verify)
    └── dest_schema.sql                            # Proven destination-schema bootstrap for the gws test app
```

### Why this structure

* **File names follow the bundle's own convention** — `<resource-key>.<resource-type>.yml` — with keys that restate the object and never repeat the suffix: `production_branch.postgres_branch.yml`, `webapp.app.yml`. Each `resources/` subfolder has a README listing what every file declares, so the structure reads without opening any file.
* **One resource per file** keeps `bundle validate` output clean: no linter recommendations, and each file stays short enough to read at a glance.
* **Folders split by concern** — `resources/lakebase/` is the data plane (project, branch, endpoint, role, database), `resources/app/` is the app, `src/app/` is your code, and `src/migration/` is the data-migration runbook (never shipped to the app).
* **Dev app names are namespaced per developer** because app names are workspace-global and, unlike jobs, are not auto-prefixed in development mode. Prod uses a stable name.
* The pristine template passes `bundle validate --strict` for both `dev` and `prod` as-is.

### Adding your app

Drop your app's files and subfolders into `src/app/` — the whole directory
is packaged and deployed. Requirements:

1. `app.yaml` inside the folder with the start `command:` and the
   `LAKEBASE_ENDPOINT` env var (`valueFrom: postgres`).
2. A dependency file (`requirements.txt` for Python, `package.json` for Node).
3. No build artifacts (`node_modules/`, `__pycache__/`, `.env`).

If your app already exists in the workspace, import it instead:

```bash
databricks bundle generate app --existing-app-name <existing-app-name> \
  --source-dir src/app --config-dir resources/app
```

### Deploy order matters (App + Lakebase)

**Deploy the app before developing locally.** The app's service principal must
create and own its Postgres schema; if you run locally first, the schema ends
up owned by your user and the app hits `permission denied` after deploy. See
`src/app/README.md` for the full pattern.

### Deploying

```bash
databricks bundle validate --strict --target dev
databricks bundle deploy --target dev
databricks bundle deploy --target prod
```

## Documentation

- For information on using **Declarative Automation Bundles in the workspace**, see: [Declarative Automation Bundles in the workspace](https://docs.databricks.com/aws/en/dev-tools/bundles/workspace-bundles)
- For details on the **Declarative Automation Bundles format** used in this bundle, see: [Declarative Automation Bundles Configuration reference](https://docs.databricks.com/aws/en/dev-tools/bundles/reference)
- For **Lakebase in bundles**, see: [Typical Lakebase project setup with Declarative Automation Bundles](https://docs.databricks.com/aws/en/oltp/projects/dabs-typical-project/)
- For **Apps + Lakebase**, see: [Add a Lakebase resource to a Databricks app](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/lakebase/)
