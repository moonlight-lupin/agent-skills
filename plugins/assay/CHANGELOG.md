# Assay (formerly dev-pipeline)

0.8.0 renamed the plugin `dev-pipeline` to `assay`. Entries below 0.8.0
shipped under the old name and retain it: the historical labels match the
GitHub release tags. The directory `plugins/assay/` is the same plugin
under its new name; the lane schema key is now `assay-lanes.v1`.

## 0.8.0

- Renamed the plugin and every surface: `plugins/dev-pipeline` →
  `plugins/assay`, the skill namespace (`dev-pipeline:*` → `assay:*`), the
  lane schema (`dev-pipeline-lanes.v1` → `assay-lanes.v1`), the project
  scope dir (`.dev-pipeline` → `.assay`), the env var
  (`DEV_PIPELINE_LANES` → `DEV_ASSAY_LANES`), and the machine override dir
  (`~/.hermes/dev-pipeline` → `~/.hermes/assay`). No behavior change.
- Machine operators: rename the override dir, then re-enable `assay` in the
  plugin list.


