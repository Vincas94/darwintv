#!/usr/bin/env bash
# build-mesa.sh: build DarwinTV's dtvdrm shim, Mesa's gallium v3d driver and
# broadcom compiler as static libraries for tvOS arm64, and link dtv-v3d-clear.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MESA_SRC="$ROOT/third_party/mesa"
PATCH_DIR="$ROOT/tools/gpu/mesa-patches"
DTVDRM_DIR="$ROOT/tools/gpu/dtvdrm"
CLEAR_SRC="$ROOT/tools/gpu/clear/dtv_v3d_clear.c"

BUILD_ROOT="$ROOT/build/mesa-tvos"
DTVDRM_BUILD="$BUILD_ROOT/dtvdrm"
PKGCONFIG_DIR="$BUILD_ROOT/pkgconfig"
STUBS_DIR="$BUILD_ROOT/stubs"
MESA_BUILD="$BUILD_ROOT/mesa"
CROSS_FILE="$BUILD_ROOT/tvos-arm64.cross"
GPU_OUT_DIR="$ROOT/build/gpu"
CLEAR_BIN="$GPU_OUT_DIR/dtv-v3d-clear"

VENV_BIN="$ROOT/.venv/bin"
MESON="$VENV_BIN/meson"
NINJA="/opt/homebrew/bin/ninja"
PKG_CONFIG="/opt/homebrew/bin/pkg-config"

if [ ! -x "$MESON" ]; then
	echo "error: $MESON not found; run scripts/bootstrap.sh" >&2
	exit 1
fi
if [ ! -x "$NINJA" ]; then
	NINJA="$(command -v ninja)"
fi
if [ ! -x "$PKG_CONFIG" ]; then
	PKG_CONFIG="$(command -v pkg-config || command -v pkgconf)"
fi
if [ ! -d "$MESA_SRC/.git" ]; then
	echo "error: $MESA_SRC not found; run scripts/fetch-mesa.sh" >&2
	exit 1
fi

export PATH="$VENV_BIN:/opt/homebrew/bin:$PATH"

SDK="$(xcrun --sdk appletvos --show-sdk-path)"
CLANG="$(xcrun --sdk appletvos -f clang)"
CLANGXX="$(xcrun --sdk appletvos -f clang++)"
AR="$(xcrun --sdk appletvos -f ar)"
STRIP="$(xcrun --sdk appletvos -f strip)"

TVOS_CFLAGS=(
	-isysroot "$SDK"
	-arch arm64
	-mtvos-version-min=16.0
	-Werror=unguarded-availability-new
)

mkdir -p "$DTVDRM_BUILD" "$PKGCONFIG_DIR" "$STUBS_DIR/IOKit.framework" "$GPU_OUT_DIR"

# 1. Build libdtvdrm.a for tvOS arm64.
echo "==> Building libdtvdrm.a (tvOS arm64)"
"$CLANG" "${TVOS_CFLAGS[@]}" -std=c11 -O2 -Wall -Wextra -Werror \
	-I"$DTVDRM_DIR" \
	-I"$MESA_SRC/include/drm-uapi" \
	-c "$DTVDRM_DIR/dtvdrm.c" \
	-o "$DTVDRM_BUILD/dtvdrm.o"
"$AR" rcs "$DTVDRM_BUILD/libdtvdrm.a" "$DTVDRM_BUILD/dtvdrm.o"

# 2. Generate libdrm.pc pointing Mesa at tools/gpu/dtvdrm and libdtvdrm.a.
cat >"$PKGCONFIG_DIR/libdrm.pc" <<EOF
prefix=$ROOT
includedir=$DTVDRM_DIR
uapidir=$MESA_SRC/include/drm-uapi
libdir=$DTVDRM_BUILD

Name: libdrm
Description: DarwinTV IOKit libdrm shim for Mesa v3d
Version: 2.4.133
Libs: -L\${libdir} -ldtvdrm
Cflags: -I\${includedir} -I\${uapidir}
EOF

# 3. Generate minimal AppleTVOS IOKit.tbd stub (AppleTVOS SDK omits IOKit.framework
#    headers/tbd even though /System/Library/Frameworks/IOKit.framework/Versions/A/IOKit
#    is present in the tvOS dyld shared cache).
cat >"$STUBS_DIR/IOKit.framework/IOKit.tbd" <<'EOF'
--- !tapi-tbd
tbd-version:     4
targets:         [ arm64-tvos ]
install-name:    '/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit'
current-version: 275
exports:
  - targets:         [ arm64-tvos ]
    symbols:         [ _IOConnectCallMethod, _IOConnectMapMemory64,
                       _IOConnectUnmapMemory64, _IOObjectRelease,
                       _IOServiceClose, _IOServiceGetMatchingService,
                       _IOServiceMatching, _IOServiceOpen ]
...
EOF

# 4. Reset third_party/mesa and apply tools/gpu/mesa-patches/*.patch in order.
echo "==> Resetting third_party/mesa and applying patches"
git -C "$MESA_SRC" checkout -- .
git -C "$MESA_SRC" clean -fdx
shopt -s nullglob
for patch in "$PATCH_DIR"/*.patch; do
	echo "    applying $(basename "$patch")"
	git -C "$MESA_SRC" apply --whitespace=nowarn "$patch"
done
shopt -u nullglob

# 5. Generate Meson cross file for tvOS arm64.
cat >"$CROSS_FILE" <<EOF
[binaries]
c = '$CLANG'
cpp = '$CLANGXX'
objc = '$CLANG'
objcpp = '$CLANGXX'
ar = '$AR'
strip = '$STRIP'
pkg-config = '$PKG_CONFIG'

[built-in options]
c_args = ['-isysroot', '$SDK', '-arch', 'arm64', '-mtvos-version-min=16.0', '-Werror=unguarded-availability-new']
cpp_args = ['-isysroot', '$SDK', '-arch', 'arm64', '-mtvos-version-min=16.0', '-Werror=unguarded-availability-new']
objc_args = ['-isysroot', '$SDK', '-arch', 'arm64', '-mtvos-version-min=16.0', '-Werror=unguarded-availability-new']
objcpp_args = ['-isysroot', '$SDK', '-arch', 'arm64', '-mtvos-version-min=16.0', '-Werror=unguarded-availability-new']
c_link_args = ['-isysroot', '$SDK', '-arch', 'arm64', '-mtvos-version-min=16.0']
cpp_link_args = ['-isysroot', '$SDK', '-arch', 'arm64', '-mtvos-version-min=16.0']
objc_link_args = ['-isysroot', '$SDK', '-arch', 'arm64', '-mtvos-version-min=16.0']
objcpp_link_args = ['-isysroot', '$SDK', '-arch', 'arm64', '-mtvos-version-min=16.0']

[properties]
pkg_config_libdir = '$PKGCONFIG_DIR'
needs_exe_wrapper = true

[host_machine]
system = 'darwin'
cpu_family = 'aarch64'
cpu = 'arm64'
endian = 'little'
EOF

# 6. Configure Mesa with Meson.
MESON_OPTS=(
	--cross-file "$CROSS_FILE"
	--buildtype=release
	-Ddefault_library=static
	-Dgallium-drivers=v3d
	-Dvulkan-drivers=[]
	-Dplatforms=[]
	-Dglx=disabled
	-Degl=disabled
	-Dgbm=disabled
	-Dopengl=false
	-Dgles1=disabled
	-Dgles2=enabled
	-Dglvnd=disabled
	-Dllvm=disabled
	-Ddraw-use-llvm=false
	-Dvalgrind=disabled
	-Dlibunwind=disabled
	-Dzstd=disabled
	-Dzlib=disabled
	-Dexpat=disabled
	-Dxmlconfig=disabled
	-Dshader-cache=disabled
	-Dlmsensors=disabled
	-Ddisplay-info=disabled
	-Dallow-kcmp=disabled
	-Dbuild-tests=false
	-Dtools=[]
	-Dvideo-codecs=[]
	-Dgallium-va=disabled
	-Dgallium-rusticl=false
	-Dgallium-mediafoundation=disabled
	-Dmicrosoft-clc=disabled
	-Dspirv-tools=disabled
	-Dperfetto=false
	-Dteflon=false
	-Dtorx=false
	-Dintel-rt=disabled
	-Dintel-elk=false
	-Dpanfrost-rust=false
)

echo "==> Configuring Mesa in $MESA_BUILD"
if [ -f "$MESA_BUILD/build.ninja" ]; then
	"$MESON" setup --reconfigure "$MESA_BUILD" "$MESA_SRC" "${MESON_OPTS[@]}"
else
	"$MESON" setup "$MESA_BUILD" "$MESA_SRC" "${MESON_OPTS[@]}"
fi

echo "==> Building Mesa static libraries for gallium v3d"
"$NINJA" -C "$MESA_BUILD" \
	src/gallium/winsys/v3d/drm/libv3dwinsys.a \
	src/gallium/drivers/v3d/libv3d.a \
	src/gallium/drivers/v3d/libv3d-v42.a \
	src/gallium/drivers/v3d/libv3d-v71.a \
	src/broadcom/libbroadcom_v3d.a \
	src/broadcom/libv3d_neon.a \
	src/broadcom/cle/libbroadcom_cle.a \
	src/broadcom/compiler/libbroadcom_compiler.a \
	src/broadcom/qpu/libbroadcom_qpu.a \
	src/broadcom/perfcntrs/libbroadcom_perfcntrs.a \
	src/broadcom/perfcntrs/libv3d-perfcntrs-v42.a \
	src/broadcom/perfcntrs/libv3d-perfcntrs-v71.a \
	src/gallium/auxiliary/libgallium.a \
	src/compiler/nir/libnir.a \
	src/compiler/libcompiler.a \
	src/util/libmesa_util.a \
	src/util/libmesa_util_simd.a \
	src/util/blake3/libblake3.a \
	src/util/libxmlconfig.a \
	src/c11/impl/libmesa_util_c11.a

# 7. Compile and link dtv-v3d-clear for tvOS arm64.
echo "==> Building $CLEAR_BIN (tvOS arm64)"
CLEAR_OBJ="$BUILD_ROOT/dtv_v3d_clear.o"
"$CLANG" "${TVOS_CFLAGS[@]}" -std=c11 -O2 -Wall -Wextra -Werror \
	-I"$DTVDRM_DIR" \
	-isystem "$MESA_SRC/include" \
	-isystem "$MESA_SRC/include/drm-uapi" \
	-isystem "$MESA_SRC/src" \
	-isystem "$MESA_SRC/src/gallium/include" \
	-isystem "$MESA_SRC/src/gallium/auxiliary" \
	-isystem "$MESA_SRC/src/gallium/drivers" \
	-isystem "$MESA_SRC/src/gallium/winsys/v3d/drm" \
	-isystem "$MESA_BUILD/src" \
	-isystem "$MESA_BUILD/src/util" \
	-isystem "$MESA_BUILD/src/util/format" \
	-c "$CLEAR_SRC" \
	-o "$CLEAR_OBJ"

MESA_LIBS=(
	"$MESA_BUILD/src/gallium/winsys/v3d/drm/libv3dwinsys.a"
	"$MESA_BUILD/src/gallium/drivers/v3d/libv3d.a"
	"$MESA_BUILD/src/gallium/drivers/v3d/libv3d-v42.a"
	"$MESA_BUILD/src/gallium/drivers/v3d/libv3d-v71.a"
	"$MESA_BUILD/src/broadcom/libbroadcom_v3d.a"
	"$MESA_BUILD/src/broadcom/libv3d_neon.a"
	"$MESA_BUILD/src/broadcom/cle/libbroadcom_cle.a"
	"$MESA_BUILD/src/broadcom/compiler/libbroadcom_compiler.a"
	"$MESA_BUILD/src/broadcom/qpu/libbroadcom_qpu.a"
	"$MESA_BUILD/src/broadcom/perfcntrs/libbroadcom_perfcntrs.a"
	"$MESA_BUILD/src/broadcom/perfcntrs/libv3d-perfcntrs-v42.a"
	"$MESA_BUILD/src/broadcom/perfcntrs/libv3d-perfcntrs-v71.a"
	"$MESA_BUILD/src/gallium/auxiliary/libgallium.a"
	"$MESA_BUILD/src/compiler/nir/libnir.a"
	"$MESA_BUILD/src/compiler/libcompiler.a"
	"$MESA_BUILD/src/util/libxmlconfig.a"
	"$MESA_BUILD/src/util/libmesa_util.a"
	"$MESA_BUILD/src/util/libmesa_util_simd.a"
	"$MESA_BUILD/src/util/blake3/libblake3.a"
	"$MESA_BUILD/src/c11/impl/libmesa_util_c11.a"
	"$DTVDRM_BUILD/libdtvdrm.a"
)

"$CLANGXX" \
	-isysroot "$SDK" \
	-arch arm64 \
	-mtvos-version-min=16.0 \
	-Wl,-dead_strip \
	-F"$STUBS_DIR" \
	"$CLEAR_OBJ" \
	"${MESA_LIBS[@]}" \
	-framework IOKit \
	-framework CoreFoundation \
	-o "$CLEAR_BIN"

echo "==> Produced:"
echo "    $DTVDRM_BUILD/libdtvdrm.a"
echo "    $MESA_BUILD/src/gallium/winsys/v3d/drm/libv3dwinsys.a"
echo "    $MESA_BUILD/src/gallium/drivers/v3d/libv3d.a"
echo "    $MESA_BUILD/src/broadcom/libbroadcom_v3d.a"
echo "    $CLEAR_BIN"
