# DarwinTV Metal discovery bundle (`tools/gpu/metal`)

Step 1 of Gate G2b ([ADR 0013](../../../docs/decisions/0013-g2b-metal-through-gallium.md)): a
minimal tvOS 16.6 Metal device bundle (`DtvMetal.bundle`) that passes `Metal.framework`'s
discovery and `MTLAddDevice` checks, logs every selector asked of it, and does no GPU work.

## Files and licences

| File | Purpose | Licence |
| --- | --- | --- |
| `DtvMetalDevice.m` | `_MTLDevice` subclass (`DtvMetalDevice`) declaring `MTLDeviceSPI`/`MTLDevice` at load and installing return-type-matched logging stubs for unimplemented required protocol methods. Ported/adapted from `oosexgang/hakios-xnu-kernel` (`e72c3ed`, `metal_driver.m` and `metal_stubdev.m`). | APSL-2.0 |
| `dtv_metal_probe.m` | `dtv-metal-probe`: toggles `MetalPluginName`/`MetalPluginClassName` on `IOAcceleratorES`, queries Metal discovery, and clears the properties. Adapted from `oosexgang/hakios-xnu-kernel` (`e72c3ed`, `metal_props.c`). | APSL-2.0 |
| `Info.plist` | `DtvMetal.bundle` bundle metadata (`NSPrincipalClass` = `DtvMetalDevice`). | MIT |
| `README.md` | This document. | MIT |

## Build

Requires Xcode with the AppleTVOS SDK:

```sh
bash scripts/build-metal.sh
```

Outputs:

- `build/gpu/metal/DtvMetal.bundle/DtvMetal` (ad-hoc signed arm64 `MH_BUNDLE`)
- `build/gpu/metal/DtvMetal.bundle/Info.plist`
- `build/gpu/dtv-metal-probe` (ad-hoc signed arm64 `MH_EXECUTE`)

## What `dtv-metal-probe` prints

Every line starts with `dtv-metal-probe:` (stdout is line-buffered; stderr is unbuffered):

- If no `IOAcceleratorES` service is published in IORegistry, it prints
  `dtv-metal-probe: no IOAcceleratorES service found` and exits `2`.
- Otherwise it sets `MetalPluginName=DtvMetal` and `MetalPluginClassName=DtvMetalDevice` via
  `IORegistryEntrySetCFProperties` (printing the returned `kern_return_t`), calls
  `MTLCreateSystemDefaultDevice()` and `MTLCopyAllDevices()` (printing each device's Objective-C
  class name and `-name`), then resets both properties to `""` (printing the returned
  `kern_return_t`).
- Exits `0` if any returned device has class `DtvMetalDevice`, `1` otherwise.
- While Metal instantiates and queries the bundle, `DtvMetalDevice` logs each invoked selector to
  stderr as `dtvmetal[<progname> <pid>]: <selector>` (first 200 lines per process, then 1 in 100).
