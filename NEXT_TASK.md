# Next task

**The work of the author on DarwinTV is closed (2026-12-06, evening).** Nothing here is a
mission in progress. This page says where the work stopped, where it was published, and what
anyone who picks it up must know.

## Where it stopped

XNU `xnu-8796.141.3`, the kernel of tvOS 16.6, boots on a real Raspberry Pi 5 to a root shell
over the network, with its whole memory, its console on HDMI and the receive interrupt of its
serial line (`STATUS.md`). The author stopped there because, without a driver for the GPU, the
result is a proof of concept rather than a system to use. Apple's `launchd` has never run: gate
B1 of [ADR 0011](docs/decisions/0011-the-root-for-tvos-two-roads.md) stops at the boot nonce
hash `BNCH` (Q53), and there is no driver for the SD card, the network or the display of
userland.

## Where it is published

- The fork, branch `hil/pi5-bringup`: <https://github.com/elkir0/darwintv>.
- The pull request to the upstream repository: <https://github.com/Vincas94/darwintv/pull/13>.
- A note to each project this one read, with what the bench measured for it:
  [`tansanrao/xnu-on-pi#1`](https://github.com/tansanrao/xnu-on-pi/issues/1),
  [`Inokinoki/xnu-bcm2711-hackintosh#1`](https://github.com/Inokinoki/xnu-bcm2711-hackintosh/issues/1),
  [`dipa-studio/ios-sweet#30`](https://github.com/dipa-studio/ios-sweet/issues/30),
  [`UniXNU/XnuPrelink#9`](https://github.com/UniXNU/XnuPrelink/issues/9).

## If someone picks it up

1. Read `AGENTS.md`, then `STATUS.md`, then `docs/ai-handoff.md`. The facts are in
   `docs/facts.md`, each with its source and a confidence; the open questions are in
   `docs/open-questions.md`, each with its test.
2. The task queue of `STATUS.md` says where to resume: the decision on `BNCH` (Q53) comes first,
   then the patches planned from `0043` in `docs/patches.md`.
3. The bench this work was measured on belongs to the author and is left off. `hil_tools/` works
   with a PiKVM, a smart plug and a serial adapter, as `hil_tools/README.md` describes, and the
   addresses of a bench go in the gitignored `hil_tools/hil.env`, never in the tree.
4. QEMU comes before any hardware (`AGENTS.md`): the kernel runs on the `virt` machine
   (`docs/building-xnu.md`).

The brief this work was run from, in French, is the content this file had before:
`git show 88c00d8:NEXT_TASK.md`. Its steps (A0 to E) are quoted in `HIL_JOURNAL.md` and in
[ADR 0011](docs/decisions/0011-the-root-for-tvos-two-roads.md).
