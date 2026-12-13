# External components

Installed separately: OpenUSD, NumPy, SciPy, Pillow, NVIDIA Warp, OVStage, OVRTX, OVStream, and optionally Isaac Sim and NVIDIA CAD Converter / HOOPS. No SDK/runtime binaries, browser-client bundle or material assets are distributed in this repository.

- [OVStage](https://github.com/NVIDIA-Omniverse/ovstage)
- [OVRTX](https://github.com/NVIDIA-Omniverse/ovrtx)
- [OVStream and WebRTC examples](https://github.com/NVIDIA-Omniverse/ovstream)
- [NVIDIA Warp](https://github.com/NVIDIA/warp)
- [OpenUSD](https://github.com/PixarAnimationStudios/OpenUSD)
- [Variant presenter reference pattern](https://github.com/NVIDIA-Omniverse/omniverse-labs/tree/main/samples/ovrtx_dev_variant_presenter)
- [CAD converter documentation and optional integration notes](https://github.com/chrismcleodnvidia/ifc-viewer-building-blocks/blob/main/docs/cad-converter-notes.md)

The existing CAD hook and reader were built for that converter's output. Nemetschek can use its own exporter/service; adapt the reader and upstream hook as described in docs/exporter-adaptation.md. The external projects retain their own distribution requirements; consult their repositories when installing them.
