# Dataset and capture contracts

`BIMSCAN_DATA` selects the dataset root (default `data/`). Each dataset has:

```text
DATASET_ID/
  project.json
  source.ifc                    # optional when registering existing USD
  model/building.usdc           # source output or reference wrapper
  model/scan-scene.usda          # optional metre-normalisation layer
  model/view-presets.usda        # generated presentation variants
  geometry/mesh.npz              # vertices, faces, face_labels
  geometry/labels.json           # preparation label index -> IFC owner
  geometry/planning.npz          # planning area samples
  geometry/audit.npz             # independent audit area samples
  plan.json                     # chosen stations and source/config revision
  survey-brief.json              # desired scope, tolerances and priorities
  runs/RUN_ID/                   # capture/checkpoints/metrics/full returns
  view/RUN_ID/                   # bounded display artifacts
```

Minimal project fields used by the application: `id`, `name`, `status` (`ready` after preparation), `metadata_backend`, `source_revision`, `runs` (array), `bounds_m`, `elements`, `triangles`. Optional `preferred_run` selects the final merged capture. Use the actual preparation pipeline rather than fabricating a ready project with no geometry.

A completed `view/RUN_ID/run.json` carries `id`, `title`, `total_points`, `stations` and optional `metrics`. Each station has `id`, `file` (relative preview file), point counts and optionally `position_m`/`floor_z_m`. Preview files are little-endian float32 N×4: X, Y, Z in metres and label index. `labels.json` is the indexed label array containing `ifc_guid`, `ifc_class` and name. This differs from the preparation label field `guid`: use `results.py` as the serialization authority.

`coverage.bin` is float32 N×4: XYZ plus status 0 (not visible), 1 (visible unsupported), 2 (visible supported at the measured threshold). These are audit sample positions, not recorded sensor returns or scanner positions. Scan positions are separate markers from the station records.

The live renderer further reduces recorded point previews to approximately 400,000 points across stations. Full-capture projections in `tools/render_full_scan.py` process recorded returns with depth testing; they are point images, not mesh renders. Read capture/run receipts for exact counts, since preview, captured and audit counts mean different things.

Coverage is sampled surface support, conditioned on the measurement's visibility model and distance tolerance. It is not calibrated scanner accuracy, proof of all-room completeness or universal AEC survey acceptance. Preserve these distinctions in product UI and presentations.
