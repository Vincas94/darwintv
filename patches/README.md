# patches

Kernel changes live here as `git format-patch` files against the pinned XNU tag.

```sh
# make a change in third_party/xnu, commit it there, then (NNNN = the next free number):
git -C third_party/xnu format-patch -1 --stdout > patches/NNNN-my-change.patch

# verify the whole series on a fresh checkout:
scripts/fetch-xnu.sh
scripts/apply-patches.sh
scripts/build-xnu.sh      # macOS with Xcode: the series has to compile too
```

Rules:

- one logical change per patch,
- `NNNN-short-description.patch`; 0001–0013 are the build series, the board series starts at 0014,
- never let an editor or a hook rewrite a `.patch`: it must stay byte-exact, and the whitespace
  hooks of `.pre-commit-config.yaml` skip this directory,
- no Apple binaries, IPSWs, kernelcaches or userland,
- APSL-2.0 for patches derived from XNU; keep Apple's notices,
- no 175 MB XNU fork in git.

The planned series and dependency order are in `docs/patches.md`.
