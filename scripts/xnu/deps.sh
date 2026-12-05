#!/usr/bin/env bash
# Dependencies of the XNU build that Xcode does not ship and the KDK normally provides,
# replaced by Apple's open sources and by Xcode's own toolchain.
#
#   scripts/xnu/deps.sh DEPS_DIR stage1 [MAKE_VAR=VALUE ...]
#       fetch the pinned sources and build the SDK overlay; no kernel tree needed
#   scripts/xnu/deps.sh DEPS_DIR stage2 [MAKE_VAR=VALUE ...]
#       build the kernel's static libraries against the exported headers of the kernel
#       tree in third_party/xnu (needs `make exporthdrs` to have run)
#
# What ends up under DEPS_DIR (never committed):
#   src/<name>/     one shallow clone per dependency, at the commit pinned below
#   sdk/            SDKROOT for the build: links to Xcode's iPhoneOS SDK, two frameworks of the
#                   macOS SDK, and a real usr/local
#   lib/kernel/     the archives the kernel links
#   build/          objects, logs
set -euo pipefail

usage() {
    sed -n '2,16p' "${BASH_SOURCE[0]}" >&2
    exit 2
}

[ $# -ge 2 ] || usage
DEPS="$(cd "$1" && pwd)" || exit 1
STAGE="$2"
shift 2

XNU="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/third_party/xnu"
SRC="$DEPS/src"
OVERLAY="$DEPS/sdk/iPhoneOS.xnu.sdk"
LOCAL="$OVERLAY/usr/local"
KLIBS="$DEPS/lib/kernel"
BUILD="$DEPS/build"

log() { echo "deps: $*"; }
die() { echo "deps: $*" >&2; exit 1; }

# --- pinned sources ------------------------------------------------------------------------
# Apple open source, published by apple-oss-distributions. Licences:
#   AvailabilityVersions  no licence file in the repository (GitHub detects none)
#   libdispatch           Apache-2.0 (LICENSE, and the header of every source file)
AVAILABILITYVERSIONS_URL=https://github.com/apple-oss-distributions/AvailabilityVersions.git
AVAILABILITYVERSIONS_COMMIT=5d9baee345b3bc72b26c71adc65f94f2d5e9ced2 # AvailabilityVersions-115.4
LIBDISPATCH_URL=https://github.com/apple-oss-distributions/libdispatch.git
LIBDISPATCH_COMMIT=ca80d30399cf4854d3b970076f83dde4a6e74e78 # libdispatch-1325.120.2 (the macOS 13 line)

# fetch NAME URL COMMIT: one commit, without history; kept if it is already at that commit
fetch() {
    local dir="$SRC/$1"
    if [ -d "$dir/.git" ] && [ "$(git -C "$dir" rev-parse HEAD)" = "$3" ]; then
        return 0
    fi
    log "fetching $1 at $3"
    rm -rf "${dir:?}"
    mkdir -p "$dir"
    git init -q "$dir"
    git -C "$dir" remote add origin "$2"
    git -C "$dir" fetch -q --depth 1 origin "$3"
    git -C "$dir" -c advice.detachedHead=false checkout -q FETCH_HEAD
}

# link TARGET LINKNAME: a symlink, rewritten only when it points elsewhere
link() {
    mkdir -p "$(dirname "$2")"
    if [ "$(readlink "$2" 2>/dev/null || true)" != "$1" ]; then
        ln -sfn "$1" "$2"
    fi
}

# update FILE: replace it with stdin only when the content differs (keeps make's time stamps)
update() {
    cat > "$1.new"
    if cmp -s "$1.new" "$1" 2>/dev/null; then
        rm -f "$1.new"
    else
        mv -f "$1.new" "$1"
    fi
}

stage1() {
    local ios_sdk mac_sdk frameworks cc_kext entry base

    for tool in git xcrun perl unifdef; do
        command -v "$tool" >/dev/null 2>&1 || die "not installed: $tool"
    done
    ios_sdk="$(xcrun -sdk iphoneos -show-sdk-path)"
    mac_sdk="$(SDKROOT=macosx xcrun -sdk macosx -show-sdk-path)"
    [ -d "$ios_sdk/usr/include" ] || die "no iPhoneOS SDK headers in $ios_sdk"
    [ -d "$mac_sdk/usr/include" ] || die "no macOS SDK headers in $mac_sdk"
    cc_kext="$(xcrun clang -print-runtime-dir)/libclang_rt.cc_kext.a"
    [ -f "$cc_kext" ] || die "Xcode does not ship $cc_kext"

    # The SDK the kernel is built against: Xcode's iPhoneOS SDK, since BCM2837 is built for
    # the embedded platform (build-xnu.sh), as links: everything except usr/local, which is a
    # real directory with what only the internal SDK carries. The iPhoneOS SDK has neither
    # Kernel.framework nor DriverKit.framework, which iig needs to read the .iig files and
    # which Apple's internal SDK has: the macOS SDK's stand in, as links too.
    base="$DEPS/sdk/.base-sdks"
    if [ ! -d "$OVERLAY/usr/include" ] ||
        [ "$(cat "$base" 2>/dev/null || true)" != "$ios_sdk $mac_sdk" ]; then
        log "building the SDK overlay from $ios_sdk and the macOS SDK's frameworks"
        rm -rf "${OVERLAY:?}"
        mkdir -p "$OVERLAY/System/Library/Frameworks" "$OVERLAY/usr"
        for entry in "$ios_sdk"/*; do
            case "$(basename "$entry")" in
            System | usr) ;;
            *) link "$entry" "$OVERLAY/$(basename "$entry")" ;;
            esac
        done
        for entry in "$ios_sdk"/System/*; do
            [ "$(basename "$entry")" = Library ] || link "$entry" "$OVERLAY/System/$(basename "$entry")"
        done
        for entry in "$ios_sdk"/System/Library/*; do
            [ "$(basename "$entry")" = Frameworks ] ||
                link "$entry" "$OVERLAY/System/Library/$(basename "$entry")"
        done
        frameworks="$mac_sdk/System/Library/Frameworks"
        for entry in "$ios_sdk"/System/Library/Frameworks/* "$frameworks/Kernel.framework" \
            "$frameworks/DriverKit.framework"; do
            link "$entry" "$OVERLAY/System/Library/Frameworks/$(basename "$entry")"
        done
        for entry in "$ios_sdk"/usr/*; do
            [ "$(basename "$entry")" = local ] || link "$entry" "$OVERLAY/usr/$(basename "$entry")"
        done
        mkdir -p "$DEPS/sdk"
        echo "$ios_sdk $mac_sdk" >"$base"
    fi

    fetch AvailabilityVersions "$AVAILABILITYVERSIONS_URL" "$AVAILABILITYVERSIONS_COMMIT"
    fetch libdispatch "$LIBDISPATCH_URL" "$LIBDISPATCH_COMMIT"

    # usr/local/libexec/availability.pl: bsd/sys/make_symbol_aliasing.sh runs it
    mkdir -p "$LOCAL/libexec" "$LOCAL/include/kernel/os" "$LOCAL/include/os" "$KLIBS"
    update "$LOCAL/libexec/availability.pl" <"$SRC/AvailabilityVersions/availability.pl"
    chmod +x "$LOCAL/libexec/availability.pl"

    # The kernel's half of libdispatch's firehose buffer header: the same unifdef flags as
    # libdispatch's own xcodeconfig/libfirehose_kernel.xcconfig (COPY_HEADERS_UNIFDEF_FLAGS;
    # unifdef exits 1 when it removed lines), and the firehose types it is compiled with.
    {
        unifdef -DKERNEL=1 -DOS_FIREHOSE_SPI=1 -DOS_VOUCHER_ACTIVITY_SPI_TYPES=1 \
            -UOS_VOUCHER_ACTIVITY_SPI "$SRC/libdispatch/os/firehose_buffer_private.h" || [ $? -eq 1 ]
    } | update "$LOCAL/include/kernel/os/firehose_buffer_private.h"
    update "$LOCAL/include/os/firehose_types.defs" \
        <"$SRC/libdispatch/src/firehose/firehose_types.defs"

    # -lcc_kext: Xcode's own compiler-rt built for kernel code
    link "$cc_kext" "$KLIBS/libcc_kext.a"
    link "$KLIBS" "$LOCAL/lib/kernel"

    # The kernel's private platform headers, which the KDK has and Xcode has not: an empty
    # directory, so that the -I the makefiles derive from KPINCDIR names one that exists.
    # The same for the platform libraries XNU adds a -L for (LDFLAGS_KERNEL_SDK).
    mkdir -p "$LOCAL/include/kernel/platform" "$KLIBS/platform"

    log "stage1 done: SDK overlay $OVERLAY"
}

stage2() {
    local hdrs="$XNU/BUILD/obj/EXPORT_HDRS" obj="$BUILD/firehose"
    local arch="${XNU_ARCH:-arm64e}"
    local machine="${XNU_MACHINE_FLAGS:--DARM64_BOARD_CONFIG_BCM2837}"
    local -a cflags

    [ -d "$hdrs/osfmk" ] || die "no exported headers in $hdrs (run: make exporthdrs)"
    [ -d "$LOCAL/lib/kernel" ] || die "stage1 has not been done"
    mkdir -p "$obj"

    # Apple's own settings for this object are xcodeconfig/libfirehose_kernel.xcconfig:
    # -mkernel -nostdinc, KERNEL=1 DISPATCH_USE_DTRACE=0 and the two OS_ATOMIC_CONFIG_*
    # defines. The Kernel.framework headers it names are the kernel tree's exported ones
    # here (the SDK's are three years newer than the sources); KERNEL_PRIVATE and
    # XNU_KERNEL_PRIVATE open their private parts, as the kernel build defines them.
    # shellcheck disable=SC2206  # XNU_MACHINE_FLAGS: one word per flag, on purpose
    cflags=(
        -arch "$arch" -c -Os -mkernel -nostdinc -fno-builtin -Wno-packed
        -DKERNEL=1 -DKERNEL_PRIVATE=1 -DXNU_KERNEL_PRIVATE -DPRIVATE=1
        -D__DARWIN_64_BIT_INO_T=1 -DDISPATCH_USE_DTRACE=0 -DOS_FIREHOSE_SPI=1
        -DOS_ATOMIC_CONFIG_MEMORY_ORDER_DEPENDENCY=1 -DOS_ATOMIC_CONFIG_STARVATION_FREE_ONLY=0
        $machine
        "-I$SRC/libdispatch" "-I$SRC/libdispatch/src" "-I$SRC/libdispatch/src/firehose"
        "-I$hdrs/osfmk" "-I$hdrs/bsd" "-I$hdrs/libkern" "-I$hdrs/libkern/os" "-I$hdrs/pexpert"
        "-I$hdrs/iokit" "-I$hdrs/security"
        "-I$XNU/libkern/firehose" "-I$XNU/EXTERNAL_HEADERS" "-I$LOCAL/include/kernel"
    )
    log "building libfirehose_kernel.a ($arch)"
    xcrun clang "${cflags[@]}" -o "$obj/firehose_buffer.o" \
        "$SRC/libdispatch/src/firehose/firehose_buffer.c"
    xcrun libtool -static -o "$KLIBS/libfirehose_kernel.a" "$obj/firehose_buffer.o"
    log "stage2 done: $KLIBS/libfirehose_kernel.a"
}

case "$STAGE" in
stage1) stage1 "$@" ;;
stage2) stage2 "$@" ;;
*) usage ;;
esac
