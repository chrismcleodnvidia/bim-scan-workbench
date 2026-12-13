# Using a Nemetschek exporter or conversion service

This Workbench was built to consume the demonstration's NVIDIA CAD Converter USD. That converter is optional. Nemetschek can supply its own USD export or service result; update the reader and preparation path to its metadata conventions. No new IFC-to-USD converter is provided here.

## Concrete adaptation points

| Current code | Existing behaviour | Adaptation |
|---|---|---|
| `pipeline.import_ifc` | Invokes `usd_convert_cad` and prepares output | Invoke the brand exporter/service, wait for its result and stage dependencies; retain source identity/revision |
| `register_usd.py` | References an existing USD entry layer without converting | Supply service/exporter output; set the appropriate reader/backend after implementing it |
| `core.bim_metadata` | Dispatches `nvidia-cad-native` to the supplied reader | Add the new backend or replace the dispatch; account for reader/dependency changes in caches |
| `native_ifc.metadata` | Reads `omni:hoops:metadata:*`, occurrence GlobalId, properties and material descriptions | Map the customer's actual USD fields/relationships to the consumer record below; source properties remain authoritative |
| `native_ifc.prepare_scan_scene` | Checks Z-up and creates a metre-scale wrapper | Validate brand units, coordinates, default prim and dependency composition; do not merely relabel units |
| `prepare.py` | Visible triangulated meshes must resolve to IFC owners | Handle the exporter's instancing/topology intentionally; preserve transform and occurrence identity |
| `pipeline.scan`, `capture.py` | Native-reader flag selects the same ownership convention in Isaac | Wire the new reader into capture too; changing inspector lookup alone is insufficient |
| `native/catalog.py`, `native_viewer.py` | Cache identity and full properties for UI | Invalidate cache versions after reader changes; test actual property rendering |

The current API contract is an in-memory dictionary, not a requirement for another external metadata file:

```python
{
  'authority': 'USD',
  'metadata_backend': 'your-exporter',
  'source_ifc_sha256': 'stable-source-revision',
  'usd_asset_root': '/Asset',
  'world_offset_m': [0, 0, 0],
  'elements': {
    'source-global-id': {
      'guid': 'source-global-id',
      'usd_prim': '/Asset/Wall',
      'ifc_class': 'IfcWall',
      'name': 'Example wall',
      'attributes': {},
      'property_sets': {},
      'materials': {},
      'surface_styles': []
    }
  }
}
```

Retain optional `container`, geometry and property information where available. Inspect `native_ifc.py` and the UI before choosing detailed value shapes. The historical `source_ifc_sha256` field acts as a revision token; existing-USD registration uses the USD entry-layer hash, explicitly labelled in its project record. It is not a full dependency-closure hash. Do not present this as an IFC hash when no IFC was supplied.

Nearest-owner resolution must distinguish an occurrence from its type definition and nested owners such as a window inside a wall. Class names alone are not identities. Preserve a stable point-label-index → source identity mapping through scans and merged results.

## First acceptance check

Select one wall and one nested window/frame with rich properties. Verify exact source identity, source class and displayed properties; change appearance/visibility without modifying source USD. Then capture a small scene and verify points resolve to the same identities. Check units and physical dimensions before interpreting coverage or distance. This establishes a useful adapter without rewriting the application or introducing an unnecessary converter.

## Dependency and coordinate caveats

The current optional `native_usd` argument to `pipeline.import_ifc` copies one file; it does not package referenced textures/layers. For a referenced asset, prefer `register_usd.py`, which keeps the source tree in place. For distribution use a deliberate dependency packaging policy. Large georeferenced coordinates, nested transforms, instancing and non-triangular geometry require targeted validation; the demo's preparation assumes explicit triangulated meshes in a Z-up/metre working scene.
