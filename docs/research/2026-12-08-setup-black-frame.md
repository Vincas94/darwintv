# Why the frame of tvOS stays black under QEMU

Study of 2026-12-08, gate G1c ([ADR 0012](../decisions/0012-resume-behind-two-gates.md)): under QEMU,
`PineBoard` launches `Setup` and `backboardd` presents, and the frame is black.
The question was whether the surface that `backboardd` presents is black, or whether the copy to the
framebuffer is wrong, and what is missing for a picture.

Method: QEMU only (the bench belongs to the session of gate G2b).
The kernel is the tree through patch 0070 with diagnostics of this study, built from a worktree of
the clone (`setup-frame`, `../darwintv-xnu-setup`); `third_party/xnu` was not touched.
The root is `root-nowd.img` of the night of 2026-12-07 (the machine identifier, the language data,
the owners of the system volume, and `FBDisableWatchdog` in the preferences of a copy), booted with
`qemu-display-prop.sh` (`notes-t3/s4/qemuroute/`, beside the IPSW).
Apple's binaries were read where they lie, in the system volume of the IPSW mounted read-only and
in the dylibs that Xcode's `dsc_extractor` takes out of its dyld cache (outside the repository,
`notes-t3/s4/setup/dsc/`); nothing of Apple's enters the repository.
No state of activation or of first setup was written, and nothing contacted Apple.

## The answer in one paragraph

CoreAnimation draws.
`backboardd` renders every frame of tvOS into a surface of its own, with the processor, and then
asks the memory-to-memory scaler of the Apple TV (`AppleM2ScalerCSCDriver`, through
`IOSurfaceAccelerator.framework`) to move that frame into the surface the display shows.
Our kernel has no such service: the move fails, QuartzCore cancels the swap, and the surface named
in the rare swaps that do end was never written.
Shown directly, the surface `backboardd` draws holds the Apple logo and the progress bar of the data
migration.
So the black is in our kernel: a service is missing.
`Setup` itself is a separate matter: under QEMU its main thread waits on `lockdownd`, which waits on
FairPlay, from the launch of its scene.

## Measures

### 1. What `backboardd` draws, and what it presents

The kernel of boot `sf-a` counts, for each surface a client unlocks for writing, its words of 32
bits (`dtvsurf_stats=100`: the first three unlocks of each surface, then every hundredth), and the
words of the surface each present copies (`dtvfb_stats=50`); it also counts the swaps begun (selector
4 of the display), ended (5) and cancelled (52).

| Line of `logs/qemu_20261208-sf-a-stats.log` | Reading |
|---|---|
| `backboardd create id 2 1920x1080 … keys 10`, `id 3 … keys 11`, `id 4 … keys 10`, `id 5 … keys 11` | the four surfaces of `backboardd`, as in every boot since 2026-12-07 |
| `backboardd unlock 1 of surface 2 1920x1080: 2073600 nonzero, 2073600 with alpha, or 0xffffffff and 0xff000000` | a whole frame: every pixel opaque, some white |
| `backboardd unlock 2400 of surface 4 …: 2073600 nonzero …` | the same at each unlock of surface 4, about one per frame |
| `present 0 swap 20 layer 0 surface 3 1920x1080: 0 nonzero, 0 with alpha` | the surface named by the swap holds nothing: never written |
| the same for presents 1 to 7 | surface 3 stays empty |
| `backboardd swaps begun 14000, ended 12, cancelled 13987` | nearly every swap is begun and cancelled |

So the copy of `DtvFramebuffer.cpp` is faithful (it copies the surface the swap names), and the
surface it is told to copy is empty, while the frame `backboardd` drew is in another surface.

### 2. The frame that is drawn

Boot `sf-b` adds a diagnostic, `dtvfb_rendered=1`: the display copies, ten times a second, the
surface `backboardd` last unlocked for writing, whatever the swaps name.
The framebuffer of the guest then shows the Apple logo and the progress bar of the data migration,
the bar advancing (`notes-t3/s4/setup/frames/b-*.png` beside the IPSW; `logs/qemu_20261208-sf-b-rendered.log`).
That is the boot screen of tvOS, drawn by CoreAnimation with the processor: QuartzCore's software
renderer runs (its `sw_new_context` is present in the QuartzCore of tvOS 16.6), and no GPU is needed
for it.

### 3. Why the frame does not reach the display (QuartzCore of tvOS 16.6, read)

- `CA::WindowServer::IOMFBDisplay::finish_update()` renders into a surface and then calls
  `IOMFBDisplay::copy_surface()` to move it into the page of the display; when the copy returns
  false, it records an error code (`0xe00002d1`, built in the function) and the swap is not ended.
- `copy_surface()` goes through `CA::WindowServer::IOSurface::copy_iosurface()`, which creates the
  accelerator once (`IOSurfaceAcceleratorCreate(NULL, NULL, &display->accel)`) and returns false when
  there is none: there is no copy by the processor on that path.
  Its other branch calls `IOSurfaceAcceleratorTransformSurface`.
- `IOSurfaceAcceleratorCreate` matches `IOServiceMatching("AppleM2ScalerCSCDriver")` (or
  `AppleSRSDriver` when a sharpener is asked) and opens it with type 0.
- `CA::ScalerUtil::ScalerLimits::limits()` reads the property `IOSurfaceAcceleratorCapabilitiesDict`
  of that service (minimum and maximum sizes, maximum up- and down-scales).
- `CA::WindowServer::AppleDisplay::framebuffer_needs_intermediate(w, h, w', h')` answers false when
  the two sizes are equal, which they are here (1920x1080): the intermediate surface is not chosen
  for a scale. What makes tvOS render into a surface of its own and copy it is not read.

The user client of the scaler, as `IOSurfaceAccelerator.framework` of tvOS 16.6 calls it (its calls
into IOKit resolved through the stubs of the dyld cache): selector 1 transforms (a structure of 0x170
bytes, the source surface id at 0, the destination id at 4, an optional completion at 8, the source
rectangle in 16.16 at 0x28, the destination rectangle at 0x58); 0 captures (0x40 bytes); 2 and 3
abort; 4 sets a custom filter (0x20 bytes); 5 answers an id; 7 configures statistics; 8 runs kernel
tests; 9 reads a histogram. A completion is an IOKit async result on the notification port of type 0
(`IOSurfaceAcceleratorGetRunLoopSource`).

### 4. Where `Setup` waits under QEMU

In boot `s4c-z` of 2026-12-07 (`logs/qemu_20261207-s4c-z-setup.log`) the sampler of 0060 took
`Setup` ten times; the line of its main thread is longer than the others and the serial line joins
it to the next, so `tools.dyldcache place` drops it. Placed by hand, the ten samples are the same:
`recvfrom` ← `liblockdown` ← `lockdown_enable_wireless_pairing` ← `Setup` ← `TVServices` ← `Setup`,
from the launch of the scene.
So under QEMU `Setup` never returns to its run loop, and the content of its scene is never
committed; on the board (2026-12-08, 01:38) its main thread was in its run loop.
The main thread of `lockdownd` waits for the reply to a MIG request that its obfuscated part sends;
read again at `0x10002b38c`, the `0x1513` stored there is the `msgh_bits` of the header, and the
message id is the high word of the constant at `0x1000cce88`: **1203**, a request of 24 bytes with no
argument and a reply of 60 bytes. Nothing further was read on that side: it belongs to FairPlay.

## Answers

1. **The surface presented is black because it is never written; the copy is right.** The frame
   `backboardd` draws is complete, in another surface.
2. **CoreAnimation renders with the processor.** The boot screen of tvOS is drawn. `Setup` launches,
   but under QEMU its main thread waits on `lockdownd` (and FairPlay) before its scene draws anything.
3. **A service of our kernel is missing: the memory-to-memory scaler**, `AppleM2ScalerCSCDriver`,
   through which QuartzCore moves each frame into the page of the display.

## The fix: a scaler of ours, by the processor

`iokit/Kernel/arm/DtvScaler.cpp` and `dtv_scaler_copy.c` (worktree `setup-frame`; written by a
fleet worker, AGY Neon, from a brief of the main session that carried the ABI above, then read and
built by the main session): a built-in service registered as `AppleM2ScalerCSCDriver` on
`IOResources`, which publishes `IOSurfaceAcceleratorCapabilitiesDict` (sizes 1 to 16384, scales up
to 16) and whose user client answers the selectors above. Selector 1 looks both surfaces up in our
`IOSurface` (`dtv_surface_copy()`), clips the two rectangles to them, copies rows when the sizes are
equal and samples the nearest pixel otherwise, then sends the completion to the notification port
when the request carries one. `dtvscaler=0` turns it off. The copy routine is plain C, built on the
host with the kernel's warning flags and tested there under ASan and UBSan
(`dtvtest/scaler/run.sh`: 70 checks).

Boot `sf-c` (`logs/qemu_20261208-sf-c-scaler.log`), the same root and arguments as `sf-a`:

| Line | Reading |
|---|---|
| `dtv scaler: AppleM2ScalerCSCDriver registered (transfers by the CPU, nearest-neighbour scaling)` | the service starts |
| `dtv scaler: backboardd opened the scaler` | QuartzCore finds it |
| `backboardd transform 1: src 2 (1920x1080) rect 0,0 0x0 … -> dst 3 (1920x1080) rect 0,0 0x0 cb=yes -> 0x0` | the frame moved from 2 to 3, whole surfaces (rectangles left at zero), with a completion |
| `transform 2: src 4 … -> dst 5 …` | the second pair: 4 into 5 |
| `swap 1 layer 0 surface 3`, `swap 2 layer 0 surface 5`, then 3 and 5 in turn | the display now alternates two pages, as on the phone of ios-sweet |
| `present 0 swap 1 layer 0 surface 3 1920x1080: 2073600 nonzero, … or 0xffffffff and 0xff000000` | the surface presented holds the frame |
| `backboardd swaps begun 1000, ended 999, cancelled 0` | no swap is cancelled any more |

The framebuffer of the guest shows the boot screen of tvOS, the Apple logo and the progress bar of
the data migration, through the display path of the kernel: `backboardd` draws, our scaler moves,
`IOMobileFramebuffer` swaps, `DtvFramebuffer` copies.
The bar advances for six minutes (the mean of the frame from 2.99 to 3.26); at +391 s of the watch,
when the migration ends and `PineBoard` launches `Setup`, the bar goes and the logo stays, to the end
of the boot (1,261 s, no panic): `backboardd swaps begun 15000, ended 14999, cancelled 0`.

## After `Setup` launches

`Setup` launches as before, and its main thread is where it was without the scaler: the nine
samples of boot `sf-c` show it in `recvfrom` under `lockdown_enable_wireless_pairing`, at the same
offsets in the cache (pc `0x18517ab44` and lr `0x18ca607a8` with the slide `0x4df4000`, which are
`0x185a56b44` and `0x18d33c7a8` with the slide `0x56d0000` of boot `s4c-z`).
The first scene of `Setup` is never drawn, and `backboardd` keeps the boot logo.
So under QEMU the screen of the first setup is behind `lockdownd`, which waits on FairPlay: the
study stops there, as asked. What the scaler gives under QEMU is the boot screen of tvOS, a frame of
Apple's interface drawn by the processor, not the screen of the first setup that G1c names.

The board differs: there, on 2026-12-08 at 01:38, the main thread of `Setup` was in its run loop at
every sample, its scene launched, and the frame black. The cause measured here (no scaler) is on the
board too, as the kernel is the same; whether `Setup` draws its first screen there once its frames
can reach the display is the next test, on the bench (`docs/open-questions.md`, the questions of this
study).

## What the boots were

| Boot | Kernel | Arguments added to those of `s4c-z` | Log |
|---|---|---|---|
| `sf-a` | through 0070 and the diagnostics | `dtvfb_stats=50 dtvsurf_stats=100` | `logs/qemu_20261208-sf-a-stats.log` |
| `sf-b` | the same, and the copy of the drawn surface | `dtvfb_rendered=1 dtvsurf_stats=1000` | `logs/qemu_20261208-sf-b-rendered.log` |
| `sf-c` | the same, and the scaler | `dtvfb_stats=100 dtvsurf_stats=1000` | `logs/qemu_20261208-sf-c-scaler.log` |

Each ran 1,260 s on `root-nowd.img` with `qemu-display-prop.sh`, the payload packed with
`--no-effaceable-storage --machine-identifier --upper-bank --ramdisk-base 0x90000000
--ramdisk-size 0x9C400000` and the kernel prelinked at the slide `0x2400000` with Apple's HFS+ and
its decompressor. The frames read with `tools.qemufb` are beside the IPSW
(`notes-t3/s4/setup/frames/`, `fbwatch-*.txt`), with the two diffs of the worktree
(`scaler.diff`, `display-diagnostics.diff`). A first boot of `sf-a` (`notes-t3/s4/setup/qemu-sf-a0-uninstrumented.log`)
ran a kernel built from a copy of the build directory of `third_party/xnu`, whose makefiles still
named the sources of that tree: it carried none of the diagnostics, and is not used here.

## What remains

- **The board** (the bench belongs to the session of gate G2b): the kernel with the scaler, the
  card with its owners, `dtvfb_hold` off. The expected lines are those of boot `sf-c`; then whether
  `Setup` draws its first screen on HDMI.
- **The patches.** The scaler is one logical change (`DtvScaler.cpp`, `dtv_scaler_copy.{c,h}`, a
  personality, two lines of `files.arm64`); the diagnostics another (`dtvfb_stats`, `dtvsurf_stats`,
  the counts of the swaps, and `dtvfb_rendered`, which shows a surface the swaps do not name and is a
  tool of diagnosis only). Neither is committed or numbered: the author decides, and the session of
  G2b adds a personality to the same table.
- **Not read:** what makes the IOMFB display of tvOS render into a surface of its own instead of the
  page (the test of `framebuffer_needs_intermediate` is not it); the pixel format of the pages on
  Apple's hardware (here both are `BGRA`, and the scaler copies words without converting).
- **Outside this study:** the request of `lockdownd` to FairPlay (message id 1203) and the wait of
  `Setup` on `lockdownd`.
