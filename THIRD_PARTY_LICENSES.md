# Third-party licenses

DarwinTV does not vendor third-party source at this time. The table records the
upstreams it fetches, patches, or references.

| Upstream | License | How it is used |
|---|---|---|
| [apple-oss-distributions/xnu](https://github.com/apple-oss-distributions/xnu) | APSL-2.0 | Fetched at a pinned tag; `patches/` are applied to it |
| [tansanrao/xnu](https://github.com/tansanrao/xnu) | XNU is APSL-2.0; the port commits of the `xnu-on-pi` branch state no licence | Research reference for non-Apple arm64, GICv2 and timer work; no code is copied |
| [tansanrao/xnu-on-pi](https://github.com/tansanrao/xnu-on-pi) | No explicit license | Design reference only; no code is copied |
| [dipa-studio/ios-sweet](https://github.com/dipa-studio/ios-sweet) | MIT (`LICENSE`, Copyright (c) 2026 dipa-studio; corrected 2026-12-06, this table said none) | Same XNU tag as here. Its kernel patches are ported into `patches/` from `0035`, each with its upstream number and notice (ADR 0010); none is ported yet |
| [oosexgang/hakios-xnu-kernel](https://github.com/oosexgang/hakios-xnu-kernel) | MIT for its own work, APSL-2.0 for what extends XNU (`NOTICE.md`) | Research reference for loader, drivers, bench tooling and userland bring-up; no code is copied |
| [UniXNU/UniXNU](https://github.com/UniXNU/UniXNU) | BSD-2-Clause-Patent (`LICENSE`) | Research reference for the UEFI road; no code is copied |
| [Inokinoki/xnu-bcm2711-hackintosh](https://github.com/Inokinoki/xnu-bcm2711-hackintosh) | Apache-2.0 | Research reference on the same XNU tag; no code is copied |
| [Raspberry Pi Linux](https://github.com/raspberrypi/linux) | GPL-2.0 | Device-tree facts and hardware addresses; no code is copied |
| [Raspberry Pi documentation](https://www.raspberrypi.com/documentation/) | CC BY-SA 4.0 / custom | Hardware and boot-flow reference |

If you believe a file is missing an attribution, open an issue and it will be
fixed.
