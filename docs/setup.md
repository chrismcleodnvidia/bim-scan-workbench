# Setup and running

## Platform and dependencies

The source application was exercised on DGX Spark / Linux ARM64. This distribution is source, not an ARM binary. Linux x86-64 and Windows require their own compatible runtime packages and validation. `pipeline.py` currently uses POSIX `fcntl` locking: replace this with a tested cross-platform process lock before using its CLI on Windows. Isaac Sim launcher paths also differ. Viewer-only paths do not use that lock.

Use Python 3.11 or newer for the application (`hashlib.file_digest` is used), with versions supported by your chosen OV libraries and OpenUSD build. See upstream requirements and examples:

- [OVStage](https://github.com/NVIDIA-Omniverse/ovstage)
- [OVRTX](https://github.com/NVIDIA-Omniverse/ovrtx)
- [OVStream](https://github.com/NVIDIA-Omniverse/ovstream), including `examples/webrtc_client`
- [RTX scan planning prerequisites](https://github.com/chrismcleodnvidia/rtx-scan-planning)
- [Isaac Sim](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/requirements.html)

Rendering/streaming requires a compatible NVIDIA GPU, driver and encoder path; Python alone is insufficient. Scanning additionally requires Isaac Sim and its RTX sensor APIs. CPU tests need OpenUSD and NumPy. Planning/measurement use SciPy and Warp; full-scan image output also uses Pillow.

`requirements-runtime-reference.txt` is the historical application package list, not a freshly qualified environment lock. First verify availability for the target platform and selected releases. Do not overwrite another application's environment to match it. `requirements-cpu.txt` is an unpinned authoring/planning dependency list, not a reproducibility claim.

```bash
python -m venv .venv
# Linux:
source .venv/bin/activate
# Windows PowerShell instead:
# .venv\Scripts\Activate.ps1
python -m pip install -r requirements-cpu.txt
# Install a compatible OVStage / OVRTX / OVStream set following upstream guidance.
python -m unittest discover -s tests -v
```

Where the OV runtime uses a different Python/OpenUSD build, keep the authoring environment separate and set `BIMSCAN_PYTHON` to its interpreter. `native_viewer.py` needs the OV runtime; `native.scene`, preparation and planning need the authoring dependencies. Do not mix incompatible OpenUSD libraries in one process.

## Browser client prerequisite

Obtain the matching NVIDIA OVStream WebRTC browser client from the selected [OVStream release/examples](https://github.com/NVIDIA-Omniverse/ovstream/tree/main/examples/webrtc_client). Supply it as `web/vendor/ov-webrtc.js`. The application expects `window.OVWebRTC.AppStreamer` and `StreamType`; check the matching example and adapt the wrapper if the release exports these differently. The third-party bundle is not redistributed here. Validate upstream's basic stream example before troubleshooting Workbench integration.

## Configuration

Create ignored `local-config.json` on the receiving machine. All entries are optional until the corresponding feature is used:

```json
{
  "isaac_sim_python": "/path/to/isaac-sim/python.sh",
  "cad_converter_python": "/path/to/optional-cad-environment/bin/python",
  "visual_material_library": "/path/to/palette/library.usda",
  "visual_materials": {
    "wood": {"prim": "/Looks/Wood"},
    "metal": {"prim": "/Looks/Metal"},
    "glass": {"prim": "/Looks/Glass"},
    "plaster": {"prim": "/Looks/Plaster"},
    "concrete": {"prim": "/Looks/Concrete"}
  }
}
```

Paths are placeholders. On Windows use actual Windows interpreter paths. Without a palette the packaged viewer retains source materials. `visual_sky_asset` is optional and expects the demo sky's `/World/DomeLight` and `/World/Looks/SkyMaterial` structure; otherwise built-in dome/sun lighting remains. Do not point it at an arbitrary USD sky without adapting `native/scene.py`.

Environment overrides: `BIMSCAN_DATA` (dataset root), `BIMSCAN_PYTHON` (authoring interpreter), `ISAAC_SIM_PYTHON`, `BIMSCAN_CAD_PYTHON`. The default data root is `data/` in this checkout.

## Input and launch

Preferred for a brand exporter/service: provide an existing USD and adapt the metadata reader as described in [exporter adaptation](exporter-adaptation.md). The supplied reader already works with the demonstrated CAD metadata convention:

```bash
python register_usd.py /path/to/building.usdc --name "Workshop building"
# Use the exact DATASET identifier printed by registration:
python native_viewer.py --dataset workshop-building-REPLACE_WITH_HASH
```

Registration creates a local wrapper referencing the original asset, preserving relative dependency resolution. Keep the original USD/dependency tree available; this is not a portable asset-packaging operation. It also prepares geometry/samples and therefore requires triangulated physical meshes, identities, and the scanning data contract even for the current viewer startup. A viewer-only importer could separate that preparation as a future adaptation.

Optional existing IFC-upload integration: after separately installing the CAD converter, `python pipeline.py import /path/to/building.ifc --name "Workshop building"`. This integration can be replaced with a Nemetschek converter or service. The converter SDK is not included. Browser Import IFC invokes this hook.

Default HTTP address is `http://127.0.0.1:8092`. `--host 0.0.0.0` allows trusted-LAN browser access. WebRTC uses signaling TCP 49130 and media UDP 48028 by default; `--signal-port`, `--media-port`, and `--port` override them. Network/firewall reachability is required in addition to HTTP. No public hosting, TLS/authentication or tenant isolation is implemented. Do not expose the demo to untrusted networks.

The application has one shared scene/camera/session; simultaneous clients are not isolated users. `server.py` alone does not provide the RTX viewport; start `native_viewer.py`.

## Scan flow

```bash
python pipeline.py plan DATASET_ID --profile precision --spacing 2 --target .99 --exterior
python pipeline.py scan DATASET_ID --profile precision
# Interrupted capture:
python pipeline.py scan DATASET_ID --profile precision --resume RUN_ID
```

The same operations are exposed in the UI. Use a small scene first. Scan profiles are synthetic sampling settings, not certified vendor scanner presets. See the [scan skill](https://github.com/chrismcleodnvidia/rtx-scan-planning) for gap-driven refinement and large captures. `tools/render_full_scan.py --help` describes the full-return point-projection output.

## Troubleshooting

- No `pxr`: use the configured authoring interpreter; verify its OpenUSD installation.
- No IFC identities: inspect actual USD metadata, then adapt `native_ifc.metadata`; do not infer identity from display names.
- Black/no stream: first test upstream OVRTX and OVStream independently; check GPU access, encoder, browser client and ports. CUDA device access must be available, not just `nvidia-smi` queries.
- Source materials instead of library: supply the complete palette and dependencies. Display materials are not LiDAR calibration.
- First load slow: composition, geometry and renderer caches warm up. Later display/visibility changes should reuse the stage. Do not reload geometry for every toggle.
- Camera walk passes through walls: expected; this controller has no collision detection.
- Changed source/dependencies: invalidate `.cache/` and regenerate dataset preparation/plans/scans as needed. Current cache fingerprints do not track the full USD dependency closure.
