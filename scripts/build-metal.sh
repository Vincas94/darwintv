#!/usr/bin/env bash
# build-metal.sh: build DarwinTV's Metal discovery stub bundle (DtvMetal.bundle)
# and probe binary (dtv-metal-probe) for tvOS 16.0+ arm64 (ADR 0013, step 1).
#
# SPDX-License-Identifier: MIT

set -euo pipefail

usage() {
	cat <<'EOF'
Usage: scripts/build-metal.sh [--help]

Build the tvOS arm64 Metal discovery bundle and probe:
  - build/gpu/metal/DtvMetal.bundle/DtvMetal  (arm64 MH_BUNDLE, ad-hoc signed)
  - build/gpu/metal/DtvMetal.bundle/Info.plist
  - build/gpu/dtv-metal-probe                 (arm64 MH_EXECUTE, ad-hoc signed)

Requires Xcode with the AppleTVOS SDK (`xcrun --sdk appletvos`).
EOF
}

for arg in "$@"; do
	case "$arg" in
	-h | --help)
		usage
		exit 0
		;;
	*)
		echo "error: unknown argument: $arg" >&2
		usage >&2
		exit 2
		;;
	esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
METAL_SRC_DIR="$ROOT/tools/gpu/metal"
DEVICE_SRC="$METAL_SRC_DIR/DtvMetalDevice.m"
PLIST_SRC="$METAL_SRC_DIR/Info.plist"
PROBE_SRC="$METAL_SRC_DIR/dtv_metal_probe.m"

GPU_OUT_DIR="$ROOT/build/gpu"
METAL_OUT_DIR="$GPU_OUT_DIR/metal"
STUBS_DIR="$METAL_OUT_DIR/stubs"
BUNDLE_DIR="$METAL_OUT_DIR/DtvMetal.bundle"
BUNDLE_BIN="$BUNDLE_DIR/DtvMetal"
BUNDLE_PLIST="$BUNDLE_DIR/Info.plist"
PROBE_BIN="$GPU_OUT_DIR/dtv-metal-probe"

SDK="$(xcrun --sdk appletvos --show-sdk-path)"
CLANG="$(xcrun --sdk appletvos -f clang)"

TVOS_OBJC_FLAGS=(
	-isysroot "$SDK"
	-arch arm64
	-mtvos-version-min=16.0
	-fno-objc-arc
	-O2
	-Wall
	-Wextra
	-Werror
)

mkdir -p "$STUBS_DIR/IOKit.framework" "$BUNDLE_DIR" "$GPU_OUT_DIR"

# Generate minimal AppleTVOS IOKit.tbd stub: AppleTVOS SDK omits IOKit.framework
# even though /System/Library/Frameworks/IOKit.framework/Versions/A/IOKit is in
# the tvOS dyld shared cache (same technique as scripts/build-mesa.sh).
cat >"$STUBS_DIR/IOKit.framework/IOKit.tbd" <<'EOF'
--- !tapi-tbd
tbd-version:     4
targets:         [ arm64-tvos ]
install-name:    '/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit'
current-version: 275
exports:
  - targets:         [ arm64-tvos ]
    symbols:         [ _IOObjectRelease, _IOObjectRetain,
                       _IORegistryEntrySetCFProperties,
                       _IOServiceGetMatchingService, _IOServiceMatching ]
...
EOF

# 1. Build DtvMetal.bundle/DtvMetal (-bundle).
#    AppleTVOS SDK's Metal.tbd exports _MTLDevice in objc-classes, so
#    _OBJC_CLASS_$__MTLDevice links directly without -Wl,-U.
echo "==> Building $BUNDLE_BIN (tvOS arm64 MH_BUNDLE)"
"$CLANG" "${TVOS_OBJC_FLAGS[@]}" \
	-bundle \
	-F"$STUBS_DIR" \
	-framework Foundation \
	-framework IOKit \
	-framework Metal \
	-lobjc \
	"$DEVICE_SRC" \
	-o "$BUNDLE_BIN"

cp "$PLIST_SRC" "$BUNDLE_PLIST"

echo "==> Signing $BUNDLE_DIR"
codesign --force --sign - "$BUNDLE_DIR"

# 2. Build dtv-metal-probe (MH_EXECUTE).
echo "==> Building $PROBE_BIN (tvOS arm64 MH_EXECUTE)"
"$CLANG" "${TVOS_OBJC_FLAGS[@]}" \
	-F"$STUBS_DIR" \
	-framework CoreFoundation \
	-framework Foundation \
	-framework IOKit \
	-framework Metal \
	-lobjc \
	"$PROBE_SRC" \
	-o "$PROBE_BIN"

echo "==> Signing $PROBE_BIN"
codesign --force --sign - "$PROBE_BIN"

echo "==> Produced:"
echo "    $BUNDLE_DIR"
echo "    $PROBE_BIN"
