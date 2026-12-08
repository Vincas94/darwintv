# tools/gpu/air — AIR to NIR frontend and `libdtv-air` dispatcher

This directory holds the AIR (Apple Intermediate Representation) to Mesa NIR
frontend, the `air_metal.c` / `air_metal.h` Gallium compiler/dispatcher library
(`libdtv-air.dylib`), and its standalone test harness (`air_metal_test.c`).

## Provenance and licence

Imported from [`oosexgang/hakios-xnu-kernel`](https://github.com/oosexgang/hakios-xnu-kernel)
at commit `e72c3ed`, directory `components/metal/tools/mesa/air/`.
All imported source files retain their original `Copyright © 2026 HakiOS
contributors` and `SPDX-License-Identifier: MIT` notices.

`scripts/build-mesa.sh` copies these files into `third_party/mesa/src/compiler/air/`
after applying `tools/gpu/mesa-patches/*.patch` and builds:

- `build/gpu/libdtv-air.dylib` (tvOS arm64, install name
  `/usr/local/lib/libdtv-air.dylib`, Gallium `v3d` + `softpipe`, linked with
  `tools/gpu/dtvdrm`)
- `build/gpu/host/libdtv-air.dylib` and `build/gpu/host/air_metal_test`
  (macOS host, Gallium `softpipe` only, no `v3d` or `dtvdrm`)

## Changes made from upstream `e72c3ed`

Only two imported files were modified; all other 15 files in this directory are
unchanged from `e72c3ed`.

### `air_metal.c`

1. **Unconditional headers outside `#ifdef GALLIUM_FREEDRENO`**: Moved
   `frontend/winsys_handle.h`, `drm-uapi/drm_fourcc.h`, `util/driconf.h`,
   `util/simple_mtx.h`, `util/blob.h`, `util/mesa-blake3.h`, `nir_serialize.h`,
   `util/xmlconfig.h`, `<errno.h>`, `<sys/resource.h>`, `<time.h>`, and (on
   `__APPLE__`) `<malloc/malloc.h>` / `<sys/sysctl.h>` out of the
   `GALLIUM_FREEDRENO` guard. HakiOS always compiled with freedreno enabled; on
   DarwinTV, host builds use softpipe only and tvOS builds use v3d + softpipe.
2. **Boot-arg name**: Renamed the software-rasteriser boot argument checked by
   `boot_asks_for_software()` from `rwa_software=` to `dtvmetal_software=` (while
   keeping the `RWA_SOFTWARE=1` environment variable unchanged).
3. **`GALLIUM_V3D` screen creation**: Replaced the `GALLIUM_FREEDRENO` block in
   `rwa_device_open()` with a `GALLIUM_V3D` block that opens DarwinTV's
   `DtvV3D` IOKit shim via `dtvdrm_open()`, initializes `v3d/driinfo_v3d.h`
   options via `driParseOptionInfo()`, and creates the Gallium screen via
   `v3d_drm_screen_create(fd, &config)` (matching `tools/gpu/clear/dtv_v3d_clear.c`),
   with explicit failure messages if `dtvdrm_open()` or `v3d_drm_screen_create()`
   fails. Stored `drm_fd` and the `driOptionCache` structs on `struct rwa_device`
   so `rwa_device_close()` and `rwa_device_open()` error cleanup release them
   cleanly.
4. **Guard freedreno/ir3 cost functions**: Guarded `pack_lone_varyings()` and
   the ir3-backed implementations of `rwa_ir3_cost()` and `rwa_ir3_pair_cost()`
   behind `#ifdef GALLIUM_FREEDRENO` (keeping `cost_now_ms()` unconditional for
   `rwa_render_create()`). When `GALLIUM_FREEDRENO` is not defined, stub
   implementations remain exported under the `rwa_*` ABI and return `-1` with
   `"this build has no freedreno/ir3 compiler"`.

### `air_to_nir.c`

1. **Mesa 27 `nir_parameter_mode` enum**: Changed `.mode = nir_var_function_temp`
   to `.mode = nir_parameter_out` in `translate_callee()` (two sites for return
   out-parameters). In Mesa 27.0.0-devel, `nir_parameter.mode` is
   `enum nir_parameter_mode` (`nir_parameter_in` / `nir_parameter_out` /
   `nir_parameter_inout`) rather than `nir_variable_mode`; passing
   `nir_var_function_temp` truncated `524288` to `0` (`nir_parameter_in`).
2. **Mesa 27 removal of `nir_split_var_copies`**: Removed the call
   `NIR_PASS(_, c.nir, nir_split_var_copies);` in `air_to_nir()`. Upstream Mesa
   27 removed `nir_split_var_copies` because `nir_lower_var_copies` (already
   called on the next line) lowers aggregate deref copies directly.

### Format 550 (DarwinTV, 2026-12-08)

`air_metal.c` serves Apple's private pixel formats 550 and 551 as `RGBA16Float`. QuartzCore of
tvOS 16.6 gives them to its intermediate targets on any machine whose MobileGestalt `ChipID` is not
`0xfe00` (where it takes `RGBA16Float` itself); HakiOS's table refused them, and `backboardd`
aborted on "Metal failed to build render pipeline" (`logs/qemu_20261208-g2b-i-notile.log`).
