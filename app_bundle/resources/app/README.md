# resources/app — the app

| File | What it declares |
| --- | --- |
| `webapp.app.yml` | The Databricks App that serves your web app: its name (namespaced per developer in dev), its source folder (`../../src/app`), and its attachment to the Lakebase database declared in `../lakebase/`. |

File names follow Databricks' mandated `<key>.<resource-type>.yml` convention.
The `.app.yml` suffix is required — `webapp` is the part we chose, and it does
not repeat the suffix.