# Agent entry point

This is a model- and tool-independent engineering handoff. Use the shell, editor and test runner available in your environment. No proprietary agent harness, MCP server or model API is required. If your tool does not auto-discover this file, read it explicitly.

## Goal and boundaries

Reuse the demonstrated Workbench as a starting point for a customer's application. Establish which existing capability supports the task before implementing anything new. Start with a small observable result. Do not rebuild the converter or invent a metadata-enrichment requirement: existing USD properties can already be queried.

Read README.md, docs/setup.md, docs/architecture.md, docs/exporter-adaptation.md, docs/data-contract.md and docs/validation.md. CLAUDE.md and llms.txt are pointers to these same documents, not separate instructions.

## Choose the task

| Goal | Inspect first | First proof |
|---|---|---|
| Run viewer | setup, native_viewer.py, native/stage.py | One rendered frame and a browser connection |
| Use a different exporter | exporter adaptation, core.py, native_ifc.py | One picked mesh resolves to its source identity and properties |
| Integrate in an existing application | architecture, native/stage.py, native/camera.py, building-blocks repo | Stage lifetime, rendering and picking in the host |
| Change materials or colours | native/materials.py, native/scene.py, native_viewer.py | Correct mesh binding and reversible appearance modes |
| Plan/capture scans | pipeline.py, planner.py, capture.py, scan-planning repo | Small capture with source identity on its returns |
| Improve coverage | results.py, scan_refinement.py, density_plan.py, tools/ | Explain an observed gap, capture additional positions, remeasure |

## Execution rules

1. Detect OS, architecture, Python, GPU/driver and installed library versions. Use matching upstream release documentation. Do not assume ARM-only or declare Windows validated.
2. Keep viewer/authoring Python and Isaac Sim Python separate when required by their dependencies. Do not install arbitrary packages into an Isaac environment.
3. Read the source before changing APIs. OV libraries evolve; the historical requirements file is not a current compatibility guarantee.
4. Preserve source USD and its dependencies. Presentation and unit-normalisation layers are application-owned. Source identities remain stable across selection, annotations and scans.
5. For a new exporter, adapt metadata lookup and preparation/capture together. Do not claim that geometry loading alone proves IFC inspection or labels work.
6. Run CPU tests first. Then validate one scene/frame/pick before a full capture. Use targeted tests for changes; do not rerun huge datasets without a reason.
7. Record exact commands, versions, results and remaining gaps. Keep results distinct from assumptions. Coverage is not calibrated real-world scanner accuracy.
8. Never commit credentials, local-config.json, datasets, generated scans/caches, third-party runtime bundles or internal notes. Do not add a licence on NVIDIA's behalf.
9. This is a single trusted-user demo server. Do not expose it publicly or describe it as a secure multi-tenant service. Production hosting requires separate application engineering.
10. Do not change a live workshop demo to qualify a new package. Use an isolated checkout, data directory and non-conflicting ports.

Completion means relevant checks in docs/validation.md passed, or the exact remaining blocker is documented. A successful import, syntax check or CPU test alone is not an end-to-end GPU demonstration.
