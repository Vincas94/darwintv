# DarwinTV Metal device bundle (`tools/gpu/metal`)

Steps 1 and 2 of Gate G2b ([ADR 0013](../../../docs/decisions/0013-g2b-metal-through-gallium.md)):
DarwinTV's full tvOS 16.6 Metal device bundle (`DtvMetal.bundle`), ported from HakiOS's
first-generation Metal driver, together with its discovery probe (`dtv-metal-probe`) and
triangle test program (`dtv-metal-triangle` + `triangle.metallib`).

## What the device is now

`DtvMetal.bundle` exports `DtvMetalDevice` (a subclass of Metal's private `_MTLDevice`) and the
full Metal object graph (`DtvMetalBuffer`, `DtvMetalTexture`, `DtvMetalSampler`,
`DtvMetalDepthStencilState`, `DtvMetalComputePipeline`, `DtvMetalRenderPipeline`,
`DtvMetalCommandQueue`, `DtvMetalCommandBuffer`, `DtvMetalRenderEncoder`,
`DtvMetalComputeEncoder`, `DtvMetalBlitEncoder`, `DtvMetalArgumentEncoder`,
`DtvMetalFunctionHandle`, `DtvMetalVisibleFunctionTable`).

- Declares conformance to both `MTLDeviceSPI` and `MTLDevice` at load / init time so tvOS 16.6's
  `MTLAddDevice` accepts the device.
- Loads `/usr/local/lib/libdtv-air.dylib` at run time via `dlopen` (never linked) and calls its
  `rwa_*` C contract (`air_metal.h`) for buffer/texture/sampler/depth-stencil allocation, AIR
  compilation, compute dispatch, render passes, blits, argument buffers, function constants, and
  fencing.
- Has **no** IOKit GPU user client or msm GEM fallback: if `libdtv-air.dylib` is absent or refuses
  to open a device, `DtvMetalDevice` still answers discovery queries and refuses buffer/pipeline
  creation with a `dtvmetal[<progname> <pid>]:` log line instead of crashing.
- Imports `IOSurface` drawables via `drawable.m` (`rwa_texture_from_surface` when exported by
  `libdtv-air.dylib`), falling back to CPU-copied textures with read-in / write-back synchronization
  when zero-copy import is unavailable (such as under QEMU `softpipe`).

## Files and licences

| File | Purpose | Licence |
| --- | --- | --- |
| `DtvMetalDevice.m` | Full Metal device and object graph (`DtvMetalDevice` and `DtvMetal*` classes). Ported from `oosexgang/hakios-xnu-kernel` (`components/metal/src/metal_driver.m`). | APSL-2.0 |
| `drawable.h` | Public interface for the IOSurface-to-texture bridge. Ported from `oosexgang/hakios-xnu-kernel` (`userland/userland/src/board/drawable.h`). | APSL-2.0 |
| `drawable.m` | IOSurface metadata validation and `rwa_texture_from_surface` bridge. Ported from `oosexgang/hakios-xnu-kernel` (`userland/userland/src/drawable.m`). | APSL-2.0 |
| `rw_null.metal` | Stand-in discard fragment shader embedded as `rw_null_air.h` at build time for `dtvmetal_generic=2`. Ported from `oosexgang/hakios-xnu-kernel` (`components/metal/src/rw_null.metal`). | APSL-2.0 |
| `air_metal.h` | C ABI contract (`rwa_*`) with `libdtv-air.dylib`. Copied from `oosexgang/hakios-xnu-kernel` (`components/metal/tools/mesa/air/air_metal.h`). | MIT |
| `dtv_metal_probe.m` | `dtv-metal-probe`: toggles `MetalPluginName`/`MetalPluginClassName` on `IOAcceleratorES`, queries Metal discovery, and clears the properties. Adapted from `oosexgang/hakios-xnu-kernel` (`components/metal/src/metal_props.c`). | APSL-2.0 |
| `dtv_metal_triangle.m` | `dtv-metal-triangle`: draws one triangle into a 64x64 `BGRA8Unorm` texture and checks centre and corner pixels. Written for DarwinTV after HakiOS's `metal_drv_test.m`. | MIT |
| `triangle.metal` | Minimal vertex (`triangle_vertex`) and fragment (`triangle_fragment`) shaders for `dtv-metal-triangle`. | MIT |
| `Info.plist` | `DtvMetal.bundle` bundle metadata (`NSPrincipalClass` = `DtvMetalDevice`). | MIT |
| `README.md` | This document. | MIT |

## Boot arguments

All HakiOS `metal_*` boot arguments are renamed to `dtvmetal_*` (read from `kern.bootargs`):

| Boot argument | Default | Meaning |
| --- | --- | --- |
| `dtvmetal_profile=N` | `30004` | Value returned by `-featureProfile` (`30004` = `MTLFeatureSet_tvOS_GPUFamily1_v4`; tvOS 16.6 aborts on HakiOS's `0`/`1`). |
| `dtvmetal_procs=a,b,...` | unset (all) | Comma-separated allowlist of process names (`getprogname()`) that receive a `DtvMetalDevice`; other processes get `nil`. |
| `dtvmetal_fc=1` | `0` (off) | Enables `_MTLFunctionInternal` specialization hooks so function constant values are registered with `rwa_constants_register`. |
| `dtvmetal_generic=0\|1\|2` | `2` | Controls CoreAnimation's generic uber shader (`fc_generic`): `0` refuses it, `1` compiles it, `2` substitutes `rw_null_fragment` (discard). |
| `dtvmetal_sync=1` | `0` (off) | Logs each draw before submission and calls `rwa_finish` after every draw. |
| `dtvmetal_skip=pat[:N],...` | unset (none) | Comma-separated substrings of `vertex/fragment` pipeline names (with optional `:N` vertex-count threshold) whose draws are skipped. Unlike HakiOS (which defaulted to `uber_vertex:4` for an Adreno 830 hang), unset skips nothing. |
| `dtvmetal_tiny=pat[:N],...` | unset (none) | Same pattern syntax as `dtvmetal_skip=`, rendering matching draws with a 1x1 scissor. |
| `dtvmetal_bisect=S` | unset (off) | Starts timed pipeline-group bisection after `S` seconds of uptime (optionally reading label names from `/usr/local/share/dtv-metal/bisect.txt`). |
| `dtvmetal_bisect_names=a,b,...` | unset | Comma-separated pipeline label substrings defining bisection phases. |
| `dtvmetal_bisect_group=G` | `-1` (all) | Refines bisection within hash group `G`. |

Notes on HakiOS's non-`metal_*` boot arguments:

- `gpu=1`: DarwinTV has no `HakiosGPU` IOKit client; kernel Metal discovery is gated by `dtvmetal=1`,
  and runtime GPU/software dispatch is governed by `/usr/local/lib/libdtv-air.dylib`.
- `rwa_software=`: read inside `libdtv-air.dylib` (outside `tools/gpu/metal/`), not by
  `DtvMetal.bundle`.

## Changes from HakiOS for tvOS 16.6 and AppleTVOS SDK

1. **Class, bundle, error-domain, and log naming:** renamed `HakiosMetal*` classes and internal
   helpers to `DtvMetal*` / `dtv*`, `HakiosSpecialized_` to `DtvSpecialized_`, error domain to
   `@"DtvMetal"`, library path to `/usr/local/lib/libdtv-air.dylib`, bisect list path to
   `/usr/local/share/dtv-metal/bisect.txt`, and log prefix to `dtvmetal[<progname> <pid>]:`
   (written to `stderr`, plus `/dev/console` when `stderr` is not a TTY).
2. **`air_metal.h` contract include:** copied HakiOS's `air_metal.h` and `#include`d it directly in
   `DtvMetalDevice.m` and `drawable.h`, removing the hand-copied `struct rwa_*` duplicates and
   renaming `struct rw_stage_in` / `struct rw_linked_function` to `struct rwa_stage_in` /
   `struct rwa_linked_function`.
3. **tvOS 16.6 `-featureProfile` and protocol setup:** kept `DtvMetalDevice`'s default profile
   `30004` (`dtvmetal_profile=`) and added both `MTLDeviceSPI` and `MTLDevice` in `ensure_spi`.
4. **No `HakiosGPU` / msm GEM fallback:** removed `_gpu`, `gpu_param`, `known_chips`, `kMsm*` /
   `kDrmGemClose`, and `kHakiosSurface`. `DtvMetalBuffer` allocates exclusively through
   `rwa_buffer_create` and refuses with a clear log line if `libdtv-air.dylib` is unavailable.
   `-[DtvMetalDevice name]` returns `rwa_device_name(_mesa)` when loaded, or
   `"DarwinTV V3D (no GPU library)"`. `drawable.m` reads `IOSurface` geometry directly through
   `IOSurface.framework` instead of `kHakiosSurface`, and drops the Adreno-specific 64-byte pitch
   check.
5. **AppleTVOS SDK and `-Wall -Wextra -Werror` fixes:**
   - Guarded `<IOKit/IOKitLib.h>` with `#if __has_include(...)` and declared `io_object_t`,
     `io_registry_entry_t`, `io_service_t`, `kIOReturnSuccess`, `IOObjectRetain`,
     `IOObjectRelease`, and `IORegistryEntryGetRegistryEntryID` (adding
     `_IORegistryEntryGetRegistryEntryID` to `build-metal.sh`'s `IOKit.tbd` stub).
   - Replaced `[MTLCommandQueueDescriptor alloc]` (marked tvOS 18.0+ in AppleTVOS SDK headers)
     with runtime lookup of `MTLCommandQueueDescriptorInternal` / `MTLCommandQueueDescriptor` so
     tvOS 16.6 does not fail dyld binding on a missing class symbol.
   - Replaced deprecated `[descriptor sampleCount]` with `[descriptor rasterSampleCount]`.
   - Typed `sid` as `MTLStageInputOutputDescriptor *` in `-pipelineForFunction:` so `attributes` /
     `layouts` resolve to the right Objective-C selector signatures.
   - Sequenced `++rw_times_` before `rw_times_ - 1` in `RW_AGAIN` (`-Wunsequenced`), silenced
     unused `_cmd` in `rw_tolerant_forward`, added missing forward method declarations on the
     private `_MTL*` and `DtvMetal*` interfaces, and replaced multi-char FourCC literals in
     `drawable.m` with a `DTV_FOURCC` macro.
   - Added `"DtvMetalBlitEncoder"` to `rw_make_tolerant()`'s class list.
   - Removed HakiOS's Adreno 830 default `"uber_vertex:4"` from `dtvmetal_skip=`.

## Build

Requires Xcode with the AppleTVOS SDK and Metal toolchain (`xcrun --sdk appletvos`):

```sh
bash scripts/build-metal.sh
```

Outputs:

- `build/gpu/metal/DtvMetal.bundle/DtvMetal` (ad-hoc signed arm64 `MH_BUNDLE`)
- `build/gpu/metal/DtvMetal.bundle/Info.plist`
- `build/gpu/metal/triangle.metallib` (Metal 3.0 / tvOS 16.0 `MTLB`)
- `build/gpu/dtv-metal-probe` (ad-hoc signed arm64 `MH_EXECUTE`)
- `build/gpu/dtv-metal-triangle` (ad-hoc signed arm64 `MH_EXECUTE`)

Note: on Xcode 26/27 where `Metal.xctoolchain` is mounted from a cryptex, `scripts/build-metal.sh`
invokes the `metal` binary beside `xcrun --sdk appletvos -f metallib` with
`-isysroot "$SDK" -std=metal3.0 -mtvos-version-min=16.0` (which targets `air64_v25-apple-tvos16.0.0`)
and embeds `rw_null.metal` as `build/gpu/metal/rw_null_air.h`.

## Running `dtv-metal-probe`

Every line starts with `dtv-metal-probe:` (stdout is line-buffered; stderr is unbuffered):

- Exits `2` if no `IOAcceleratorES` service is published in IORegistry.
- Otherwise sets `MetalPluginName=DtvMetal` and `MetalPluginClassName=DtvMetalDevice`, calls
  `MTLCreateSystemDefaultDevice()` and `MTLCopyAllDevices()`, clears both properties, and exits
  `0` if `DtvMetalDevice` was returned (`1` otherwise).

## Running `dtv-metal-triangle`

Place `DtvMetal.bundle` in `/System/Library/Extensions/DtvMetal.bundle`, `libdtv-air.dylib` at
`/usr/local/lib/libdtv-air.dylib`, and `triangle.metallib` at
`/usr/local/share/dtv-metal/triangle.metallib` (or pass a custom path as `argv[1]`), boot with
`dtvmetal=1` (and `MetalPluginName`/`MetalPluginClassName` published), then run:

```sh
/usr/local/bin/dtv-metal-triangle [/path/to/triangle.metallib]
```

What it does:

1. Calls `MTLCreateSystemDefaultDevice()`.
2. Loads the `.metallib` and looks up `triangle_vertex` and `triangle_fragment`.
3. Builds a `BGRA8Unorm` render pipeline, uploads a 3-vertex triangle buffer covering NDC
   `[-0.6, 0.6] x [-0.6, 0.6]`, clears a 64x64 `BGRA8Unorm` texture to opaque black `(0, 0, 0, 1)`,
   draws the triangle (`float4(1.0, 0.5, 0.0, 1.0)`), waits for completion, and reads pixels back
   with `-getBytes:`.
4. Verifies centre pixel `(32, 32)` is orange `BGRA=(0, 128±2, 255, 255)` and all four corners
   `(0, 0)`, `(63, 0)`, `(0, 63)`, `(63, 63)` are clear black `BGRA=(0, 0, 0, 255)`.

Exit codes:

- `0`: prints `dtv-metal-triangle: ok`.
- `1`: draw completed, but one or more checked pixels differed (prints what differed).
- `2`: device, library, pipeline, allocation, or command buffer refused (prints the refusal without
  crashing).
