# Third-party licenses

DarwinTV does not vendor third-party source trees. The table records the upstreams it
fetches, patches, references, or ports code from; the licence of a ported patch is
reproduced below the table.

| Upstream | License | How it is used |
|---|---|---|
| [apple-oss-distributions/xnu](https://github.com/apple-oss-distributions/xnu) | APSL-2.0 | Fetched at a pinned tag; `patches/` are applied to it |
| [tansanrao/xnu](https://github.com/tansanrao/xnu) | XNU is APSL-2.0; the port commits of the `xnu-on-pi` branch state no licence | Research reference for non-Apple arm64, GICv2 and timer work; no code is copied |
| [tansanrao/xnu-on-pi](https://github.com/tansanrao/xnu-on-pi) | No explicit license | Design reference only; no code is copied |
| [dipa-studio/ios-sweet](https://github.com/dipa-studio/ios-sweet) | MIT (`LICENSE`, Copyright (c) 2026 dipa-studio; corrected 2026-12-06, this table said none) | Same XNU tag as here. Its kernel patches are ported into `patches/` from `0035`, each with its upstream number and notice (ADR 0010), and each has a row in the provenance table of `patches/README.md`; the first is `0036`, from its `0014-sweet-kernel-hmac-prng.patch` (text below) |
| [oosexgang/hakios-xnu-kernel](https://github.com/oosexgang/hakios-xnu-kernel) | MIT for its own work, APSL-2.0 for what extends XNU (`NOTICE.md`) | Research reference for loader, drivers, bench tooling and userland bring-up; no code is copied |
| [UniXNU/UniXNU](https://github.com/UniXNU/UniXNU) | BSD-2-Clause-Patent (`LICENSE`) | Research reference for the UEFI road; no code is copied |
| [Inokinoki/xnu-bcm2711-hackintosh](https://github.com/Inokinoki/xnu-bcm2711-hackintosh) | Apache-2.0 | Research reference on the same XNU tag; no code is copied |
| [Raspberry Pi Linux](https://github.com/raspberrypi/linux) | GPL-2.0 | Device-tree facts and hardware addresses; no code is copied |
| [Raspberry Pi documentation](https://www.raspberrypi.com/documentation/) | CC BY-SA 4.0 / custom | Hardware and boot-flow reference |

## dipa-studio/ios-sweet

The `LICENSE` of the repository at `45263be`, as it is:

```text
MIT License

Copyright (c) 2026 dipa-studio

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

If you believe a file is missing an attribution, open an issue and it will be
fixed.
