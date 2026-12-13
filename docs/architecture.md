# Architecture and source map

```mermaid
flowchart LR
  Export[Brand exporter or conversion service] --> USD[USD and its dependency tree]
  Optional[Optional existing CAD import hook] --> USD
  USD --> Reader[IFC metadata reader]
  USD --> Compose[Application presentation layers]
  Reader --> Compose
  Compose --> Stage[OVStage]
  Stage --> RTX[OVRTX]
  RTX --> Stream[OVStream]
  Stream --> Browser[HTML application]
  Browser --> Commands[HTTP commands and streamed input]
  Commands --> Stage
  Reader --> Inspector[IFC inspector and class groups]
  Inspector --> Browser
  USD --> Prepare[Mesh and identity preparation]
  Prepare --> Plan[Warp-based scan planning]
  Plan --> Isaac[Isaac Sim RTX LiDAR]
  Isaac --> Results[Returns and IFC labels]
  Results --> Measure[Coverage and gap analysis]
  Results --> Compose
  Measure --> Plan
```

The optional CAD hook is how the demonstration obtained USD. Replace it with a brand exporter/service and adapt the reader; the renderer is not architecturally tied to that converter.

| Files | Responsibility |
|---|---|
| `native_viewer.py` | Runtime owner, command queue, renderer, stage updates, streaming, input and picking |
| `native/stage.py` | OVStage ownership, registered queries, scene loading/update interface |
| `native/camera.py` | Orbit/fly/fixed-height walk, fit/focus and input state |
| `native/scene.py` | Presentation composition, lights, camera/render product, scan points and coverage points |
| `native/variants.py` | Application visibility variants and source design-variant selection |
| `native/materials.py` | Optional class/material/opacity-based visual palette assignment |
| `native/catalog.py` | Lightweight object index plus SQLite full-property cache |
| `native_ifc.py` | Current CAD USD reader, nearest-owner lookup, nonphysical exclusions, unit wrapper |
| `core.py` | Dataset/configuration contracts and metadata dispatch |
| `register_usd.py` | Register an existing USD with a local reference wrapper; no converter invocation |
| `pipeline.py` | Import hook and serial plan/capture/report jobs |
| `server.py` | Static UI/data/API delivery and background job queue |
| `web/` | Browser UI, inspector, appearance controls, navigation and WebRTC client integration |
| `prepare.py`, `geometry_ops.py` | Triangulated world-space meshes, labels, independent planning/audit samples and ray queries |
| `planner.py`, `density_plan.py`, `tools/` | Candidate stations, coverage selection and gap/density refinement |
| `capture.py` | Isaac Sim RTX sensor capture and point identity association |
| `results.py`, `merge_runs.py`, `scan_refinement.py`, `survey.py` | Capture packaging, measurement, merge/refinement and reports |

## Ownership and updates

The source USD stays unchanged. The application composes visibility, camera, lighting, point-display and optional material layers. OVStage owns the runtime scene; OVRTX renders it; OVStream delivers pixels/input. Browser controls are not another geometry renderer. A loader thread prepares layers; the runtime owner applies commands. Keep stage lifetime separate from browser/viewport lifetime when embedding this in another application.

Material assignments are visual assumptions. IFC colours are category selection-group styling, not construction materials. White mode is a renderer override. The class legend and inspector share source identities; resolve picked child meshes to their nearest IFC owner.

## Caches

- `.cache/native`: prepared presentation layers and scene information.
- `.cache/catalog`: object index and SQLite property lookup.
- `.cache/bim-metadata`: rebuildable metadata cache.
- `.cache/ujitso`: renderer-derived cache.
- `data/<id>/geometry` and `view`: preparation and scan-display outputs.

These avoid reloading a building for visibility, selection or camera changes. They are not authoritative BIM data. Current fingerprints do not cover every referenced asset or material dependency; clear affected caches and reprepare after changing those. Model switching must discard stale selection IDs and command state.

## Extension boundaries

Use the [building blocks](https://github.com/chrismcleodnvidia/ifc-viewer-building-blocks) for integration into an existing desktop/web product and the upstream Playground walking controller if collision-aware walking is needed. The custom browser UI is one host implementation, not a required delivery format. OV Annotators camera-dataset annotation is documented in the building-blocks repository; it is not wired into this Workbench UI.

For production, the HTTP server, job management, storage, authentication and session ownership all need design work. The current app is a trusted workshop reference, not a multi-tenant platform.
