# Validation and limitations

The original application was demonstrated on Linux ARM64 / DGX Spark with building inspection, appearance/visibility changes, scans and large point datasets. The extracted repository must still be GPU-qualified from a fresh checkout. No Windows or Linux x86-64 end-to-end claim is made.

## Automated checks

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
node --check web/app.js
```

CPU tests cover camera navigation, presentation variants/source immutability and packaged source composition. They do not establish renderer or sensor compatibility. See `VALIDATION.md` for the actual extraction checks performed.

## Receiving-machine checklist

1. Record OS/architecture, Python, GPU/driver and exact dependency versions.
2. Run upstream renderer and streaming examples; then verify the configured browser client.
3. Register a small supported USD, render one frame, connect browser and verify fit/orbit/fly/walk.
4. Pick a nested mesh and check its IFC identity/properties; select the same element from the inspector.
5. Check Materials/White/IFC-class modes and legend. Toggle walls/ceilings and confirm no source change or full reload.
6. Switch datasets and test connection recovery, stale selections and cache invalidation.
7. If scans are needed, capture a few stations, validate point-to-IFC labels and distinguish return points from coverage samples/station markers.
8. Refine an identified coverage gap, measure the result and preserve source/capture revision evidence.
9. Only then run large captures. Keep failed or partial captures distinguishable from final results.

## Known boundaries

- Fixed-height walkthrough, not collision-aware navigation or evacuation simulation.
- Native metadata convention requires adaptation for a different exporter; properties/relationships available depend on that output.
- Triangle meshes, units, default prim and explicit identities are required by preparation. Curves, instancing and georeferencing need additional handling/verification.
- Material inference is presentation only; transparency recognition is limited and not sensor calibration.
- Application caches do not track complete asset dependency closure.
- The saved name-change proposal in the UI is a review artifact, not an IFC application round trip.
- Shared scene/camera, local job queue, no tenant isolation, authentication or production scheduler.
- Runtime package list is historical; browser bundle and GPU dependencies are separately supplied.
- `pipeline.py` POSIX locking requires a Windows adaptation. No automatic cross-platform certification follows from Python source availability.
