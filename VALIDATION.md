# Packaging validation

The following checks were run on Linux ARM64 during extraction:

- Nine CPU tests passed: five camera tests, three variant tests, one existing-USD registration/preparation/composition test.
- Registration fixture: one triangulated wall, preserved source bytes, correct IFC owner after composition, source-material fallback without a private palette.
- Python source compilation passed.
- Browser application JavaScript syntax passed (`node --check web/app.js`).
- Local module dependencies and relative Markdown links checked.
- Public source allowlist excludes datasets, credentials, local configuration, private reports, old converter implementation and third-party binary/client bundles.

These checks use OpenUSD on CPU. They do not constitute a fresh-checkout OVRTX/OVStream/Isaac Sim integration run. See docs/validation.md for the receiving-machine GPU checklist. The original Spark application demonstrated those GPU workflows; this package has path/configuration cleanup and an additional existing-USD registration entry point.
