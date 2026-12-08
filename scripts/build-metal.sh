#!/usr/bin/env bash
# build-metal.sh: build DarwinTV's Metal device bundle (DtvMetal.bundle),
# discovery probe (dtv-metal-probe), triangle test (dtv-metal-triangle),
# and triangle shader library (triangle.metallib) for tvOS 16.0+ arm64
# (ADR 0013, steps 1 and 2).
#
# SPDX-License-Identifier: MIT

set -euo pipefail

usage() {
	cat <<'EOF'
Usage: scripts/build-metal.sh [--help]

Build the tvOS arm64 Metal device bundle, tools, and shader library:
  - build/gpu/metal/DtvMetal.bundle/DtvMetal  (arm64 MH_BUNDLE, ad-hoc signed)
  - build/gpu/metal/DtvMetal.bundle/Info.plist
  - build/gpu/metal/triangle.metallib         (Metal 3.0 / tvOS 16.0 MTLB)
  - build/gpu/dtv-metal-probe                 (arm64 MH_EXECUTE, ad-hoc signed)
  - build/gpu/dtv-metal-triangle              (arm64 MH_EXECUTE, ad-hoc signed)

Requires Xcode with the AppleTVOS SDK and Metal toolchain (`xcrun --sdk appletvos`).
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
DRAWABLE_SRC="$METAL_SRC_DIR/drawable.m"
RW_NULL_METAL="$METAL_SRC_DIR/rw_null.metal"
PLIST_SRC="$METAL_SRC_DIR/Info.plist"
PROBE_SRC="$METAL_SRC_DIR/dtv_metal_probe.m"
TRIANGLE_SRC="$METAL_SRC_DIR/dtv_metal_triangle.m"
TRIANGLE_METAL="$METAL_SRC_DIR/triangle.metal"

GPU_OUT_DIR="$ROOT/build/gpu"
METAL_OUT_DIR="$GPU_OUT_DIR/metal"
STUBS_DIR="$METAL_OUT_DIR/stubs"
BUNDLE_DIR="$METAL_OUT_DIR/DtvMetal.bundle"
BUNDLE_BIN="$BUNDLE_DIR/DtvMetal"
BUNDLE_PLIST="$BUNDLE_DIR/Info.plist"
RW_NULL_AIR="$METAL_OUT_DIR/rw_null.air"
RW_NULL_HDR="$METAL_OUT_DIR/rw_null_air.h"
TRIANGLE_AIR="$METAL_OUT_DIR/triangle.air"
TRIANGLE_METALLIB="$METAL_OUT_DIR/triangle.metallib"
PROBE_BIN="$GPU_OUT_DIR/dtv-metal-probe"
TRIANGLE_BIN="$GPU_OUT_DIR/dtv-metal-triangle"

SDK="$(xcrun --sdk appletvos --show-sdk-path)"
CLANG="$(xcrun --sdk appletvos -f clang)"
METALLIB="$(xcrun --sdk appletvos -f metallib)"
# Use the metal binary alongside metallib in Metal.xctoolchain when present:
# on Xcode 26/27, XcodeDefault.xctoolchain/usr/bin/metal is a shim that can
# fail to locate the cryptex-mounted Metal toolchain under xcrun.
METAL_SIBLING="$(dirname "$METALLIB")/metal"
if [ -x "$METAL_SIBLING" ]; then
	METAL="$METAL_SIBLING"
else
	METAL="$(xcrun --sdk appletvos -f metal)"
fi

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

TVOS_METAL_FLAGS=(
	-isysroot "$SDK"
	-std=metal3.0
	-mtvos-version-min=16.0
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
                       _IORegistryEntryGetRegistryEntryID,
                       _IORegistryEntrySetCFProperties,
                       _IOServiceGetMatchingService, _IOServiceMatching ]
...
EOF

# 1. Compile rw_null.metal -> rw_null.air -> rw_null_air.h (embedded null
#    fragment shader stand-in for dtvmetal_generic=2).
echo "==> Building $RW_NULL_HDR (Metal 3.0 / tvOS 16.0 AIR)"
"$METAL" "${TVOS_METAL_FLAGS[@]}" -c "$RW_NULL_METAL" -o "$RW_NULL_AIR"
python3 - "$RW_NULL_AIR" "$RW_NULL_HDR" <<'PY'
import sys
data = open(sys.argv[1], "rb").read()
rows = [", ".join(f"0x{b:02x}" for b in data[i : i + 16]) for i in range(0, len(data), 16)]
with open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write("/* Generated from tools/gpu/metal/rw_null.metal by scripts/build-metal.sh. */\n")
    f.write("static const unsigned char rw_null_air[] = {\n\t" + ",\n\t".join(rows) + "\n};\n")
    f.write(f"static const unsigned int rw_null_air_len = {len(data)}u;\n")
PY

# 2. Compile triangle.metal -> triangle.air -> triangle.metallib.
echo "==> Building $TRIANGLE_METALLIB (Metal 3.0 / tvOS 16.0 MTLB)"
"$METAL" "${TVOS_METAL_FLAGS[@]}" -c "$TRIANGLE_METAL" -o "$TRIANGLE_AIR"
"$METALLIB" "$TRIANGLE_AIR" -o "$TRIANGLE_METALLIB"

# 3. Build DtvMetal.bundle/DtvMetal (-bundle).
#    AppleTVOS SDK's Metal.tbd exports _MTLDevice and the _MTL* base classes,
#    so they link directly without -Wl,-U. libdtv-air.dylib is loaded at run
#    time via dlopen and must NOT be linked here.
echo "==> Building $BUNDLE_BIN (tvOS arm64 MH_BUNDLE)"
"$CLANG" "${TVOS_OBJC_FLAGS[@]}" \
	-bundle \
	-I"$METAL_SRC_DIR" \
	-I"$METAL_OUT_DIR" \
	-F"$STUBS_DIR" \
	-framework CoreFoundation \
	-framework Foundation \
	-framework IOKit \
	-framework IOSurface \
	-framework Metal \
	-lobjc \
	"$DEVICE_SRC" \
	"$DRAWABLE_SRC" \
	-o "$BUNDLE_BIN"

cp "$PLIST_SRC" "$BUNDLE_PLIST"

echo "==> Signing $BUNDLE_DIR"
codesign --force --sign - "$BUNDLE_DIR"

# 4. Build dtv-metal-probe (MH_EXECUTE).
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

# 5. Build dtv-metal-triangle (MH_EXECUTE).
echo "==> Building $TRIANGLE_BIN (tvOS arm64 MH_EXECUTE)"
"$CLANG" "${TVOS_OBJC_FLAGS[@]}" \
	-F"$STUBS_DIR" \
	-framework CoreFoundation \
	-framework Foundation \
	-framework IOKit \
	-framework Metal \
	-lobjc \
	"$TRIANGLE_SRC" \
	-o "$TRIANGLE_BIN"

echo "==> Signing $TRIANGLE_BIN"
codesign --force --sign - "$TRIANGLE_BIN"

echo "==> Produced:"
echo "    $BUNDLE_DIR"
echo "    $TRIANGLE_METALLIB"
echo "    $PROBE_BIN"
echo "    $TRIANGLE_BIN"
