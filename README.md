# BIM Scan Workbench — reference application

An alpha workshop starting point for inspecting building USD, exploring IFC properties, and planning, capturing and reviewing synthetic RTX LiDAR scans. Intended to be read and adapted by engineers and coding agents, including Claude and other tools. No particular model, agent service or API key is required.

**Agents: start with [AGENTS.md](AGENTS.md), then [setup](docs/setup.md) and [exporter adaptation](docs/exporter-adaptation.md).** Humans can follow the same instructions.

This is the application source behind the Spark demonstration, packaged separately from its datasets and machine configuration. It is not an official NVIDIA product or a production deployment. The packaged extraction has CPU tests; fresh-clone GPU rendering, streaming and scan capture remain to be qualified on the receiving machine.

## What is included

- OVStage-managed scene, OVRTX rendering and OVStream browser delivery.
- Fit, focus, orbit, fly and fixed-height walkthrough (no collision detection).
- IFC element inspector, search, class legend and two-way selection.
- Source/library materials, White mode, IFC class colours and visibility controls.
- USD design variants and safeguards against displaying a scan for a changed design.
- Optional scan planning, Isaac Sim RTX LiDAR capture, per-point IFC labels, coverage measurements, refinement and full-point projection images.
- Existing IFC upload/conversion hook and an existing-USD entry point.

> **Exporter caveat:** This Workbench was demonstrated using USD produced by NVIDIA CAD Converter. It can be adapted to consume USD from Nemetschek's own exporter or conversion service. The current IFC lookup expects NVIDIA CAD Converter metadata conventions; update that lookup to match the identities, properties and relationships authored by the alternative exporter. The NVIDIA converter is an optional upstream integration, not a required architectural choice. See [adaptation points](docs/exporter-adaptation.md).

No converter SDK, runtime binaries, browser-client bundle, material library, customer branding, datasets or internal reports are included. Install upstream components separately. The earlier experimental conversion/enrichment implementation is not part of this repository.

## Read in this order

| Document | Purpose |
|---|---|
| [Agent entry point](AGENTS.md) | Task selection, read order, constraints and completion checks |
| [Setup](docs/setup.md) | Prerequisites, commands, ports, platform caveats and troubleshooting |
| [Architecture](docs/architecture.md) | Source map, stage ownership, UI, data and caches |
| [Exporter adaptation](docs/exporter-adaptation.md) | Integrate a brand exporter/service and its metadata conventions |
| [Data contract](docs/data-contract.md) | Projects, scan artifacts, identities and units |
| [Validation](docs/validation.md) | What was demonstrated, tested and still needs verification |

## Related packages

- [IFC viewer building blocks](https://github.com/chrismcleodnvidia/ifc-viewer-building-blocks): upstream viewer/Blender/walkthrough references, IFC lookup, material-assignment helper and OV Annotators experiment.
- [RTX scan planning skill](https://github.com/chrismcleodnvidia/rtx-scan-planning): agent-facing scan planning, capture, refinement and visualisation guidance. This application retains its own integration snapshot; improvements must be reconciled deliberately rather than assuming automatic synchronisation.

A useful starting instruction for any coding agent:

> Read AGENTS.md and the linked setup and architecture documents. Inspect this machine and report which prerequisites are available. I want to [run the viewer / use our exported USD / adapt the IFC reader / run scans / embed the viewer]. Reuse the existing code, make the smallest necessary changes, and perform the relevant validation checklist. Do not assume a specific CPU architecture or that our metadata matches the demo exporter.
