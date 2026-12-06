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
#   build/          objects, logs; kernel_private/, the Kernel framework's private headers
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
#   libpthread            Apple Public Source License 2.0 (the header of kern/kern_support.c,
#                         kern_synch.c, kern_internal.h, kern_trace.h and synch_internal.h; the
#                         repository carries no licence file, GitHub detects none)
AVAILABILITYVERSIONS_URL=https://github.com/apple-oss-distributions/AvailabilityVersions.git
AVAILABILITYVERSIONS_COMMIT=5d9baee345b3bc72b26c71adc65f94f2d5e9ced2 # AvailabilityVersions-115.4
LIBDISPATCH_URL=https://github.com/apple-oss-distributions/libdispatch.git
LIBDISPATCH_COMMIT=ca80d30399cf4854d3b970076f83dde4a6e74e78 # libdispatch-1325.120.2 (the macOS 13 line)
LIBPTHREAD_URL=https://github.com/apple-oss-distributions/libpthread.git
LIBPTHREAD_COMMIT=a6c70ca0e544347a0377babf748f831577ec24f9 # libpthread-514.100.2 (2023-06-13)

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
    fetch libpthread "$LIBPTHREAD_URL" "$LIBPTHREAD_COMMIT"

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

# --- the kernel half of libpthread ----------------------------------------------------------
# The components of the exported headers that make up the Kernel framework, in the order the
# kernel's own compile lines name them (makedefs/MakeInc.def, INCFLAGS_IMPORT).
FRAME_COMPONENTS=(osfmk bsd libkern iokit pexpert libsa security san)

# KPINCFRAME_UNIFDEF of makedefs/MakeInc.def for PLATFORM=iPhoneOS: the flags installhdrs gives
# unifdef for the private headers of Kernel.framework, the ones the KDK hands a kernel extension.
FRAME_UNIFDEF=(
    -DXNU_PLATFORM_iPhoneOS
    -UXNU_PLATFORM_MacOSX -UXNU_PLATFORM_DriverKit -UXNU_PLATFORM_iPhoneSimulator
    -UXNU_PLATFORM_iPhoneNanoSimulator -UXNU_PLATFORM_tvSimulator -UXNU_PLATFORM_AppleTVSimulator
    -UXNU_PLATFORM_WatchSimulator -UXNU_PLATFORM_iPhoneOSNano -UXNU_PLATFORM_tvOS
    -UXNU_PLATFORM_AppleTVOS -UXNU_PLATFORM_WatchOS -UXNU_PLATFORM_BridgeOS
    -UMACH_KERNEL_PRIVATE -UBSD_KERNEL_PRIVATE -UIOKIT_KERNEL_PRIVATE -ULIBKERN_KERNEL_PRIVATE
    -ULIBSA_KERNEL_PRIVATE -UPEXPERT_KERNEL_PRIVATE -UXNU_KERNEL_PRIVATE
    -DKERNEL_PRIVATE -DKERNEL -DPRIVATE -UDRIVERKIT -U_OPEN_SOURCE_ -U__OPEN_SOURCE__
)

# kernel_private_frame HDRS: build/kernel_private, the private headers of the Kernel framework
# made from the exported headers HDRS; made again when one of them, or the flags, changes
kernel_private_frame() {
    local hdrs="$1" dst="$BUILD/kernel_private" stamp="$BUILD/kernel_private.stamp"
    local d f

    if [ -f "$stamp" ] && [ "$(cat "$stamp")" = "${FRAME_UNIFDEF[*]}" ] &&
        [ -z "$(find "$hdrs" -type f -newer "$stamp" -print -quit)" ]; then
        return 0
    fi
    log "making the Kernel framework's private headers from $hdrs"
    rm -rf "$dst"
    mkdir -p "$dst"
    for d in "${FRAME_COMPONENTS[@]}"; do
        cp -R "$hdrs/$d" "$dst/$d"
    done
    while IFS= read -r -d '' f; do
        # unifdef exits 1 when it removed lines and 2 when it could not parse the file
        if unifdef "${FRAME_UNIFDEF[@]}" "$f" >"$f.unifdef"; then
            rm -f "$f.unifdef"
        elif [ $? -eq 1 ]; then
            mv -f "$f.unifdef" "$f"
        else
            die "unifdef failed on ${f#"$dst/"}"
        fi
    done < <(find "$dst" -type f -name '*.h' -print0)
    echo "${FRAME_UNIFDEF[*]}" >"$stamp"
}

# pthread_kernel ARCH: lib/kernel/libpthread_kern.a, the kernel half of libpthread.  Apple
# ships it as pthread.kext; a kernel that loads no kext carries it in its image instead
# (third_party/xnu, bsd/pthread/pthread_static.c).  The three sources are those of the kext
# target of libpthread.xcodeproj, unchanged.
#
# Apple's own settings for them are libpthread's xcodescripts/kext.xcconfig: -Os, gnu11 and the
# six macros below, and what Xcode compiles a kernel extension with: -mkernel, -nostdinc,
# -fno-builtin, KERNEL, KERNEL_PRIVATE and PRIVATE.  The headers are the Kernel framework's
# private ones (kernel_private_frame), not those the kernel's own files are compiled with: the
# kernel's view declares struct ksyn_waitq_element opaque (bsd/sys/pthread_internal.h) where
# libpthread defines it.
#   -Wno-int-conversion, -Wno-sign-conversion, -Wno-implicit-int-conversion
#                          warnings of today's clang in sources that predate them; the first
#                          is an error since clang 16
#   -isysroot, -miphoneos-version-min
#                          the platform of the kernel (build-xnu.sh), and no warning about a
#                          sysroot.  TargetConditionals.h, which libpthread includes for
#                          TARGET_OS_OSX, reads the deployment target; the SDK's usr/include is
#                          on the path for that header
#   -g                     its debug information ends in the kernel's dSYM
pthread_kernel() {
    local arch="$1" lp="$SRC/libpthread"
    local frame="$BUILD/kernel_private" obj="$BUILD/pthread"
    local sdk sdk_version component f
    local -a cflags objects=()

    sdk="$(xcrun -sdk iphoneos -show-sdk-path)"
    sdk_version="$(xcrun -sdk iphoneos -show-sdk-version)"
    kernel_private_frame "$XNU/BUILD/obj/EXPORT_HDRS"
    mkdir -p "$obj"
    cflags=(
        -arch "$arch" -c -Os -g -mkernel -nostdinc -fno-builtin -fno-common -std=gnu11
        -isysroot "$sdk" -miphoneos-version-min="$sdk_version"
        -Wno-int-conversion -Wno-sign-conversion -Wno-implicit-int-conversion -Wno-packed
        -DKERNEL=1 -DKERNEL_PRIVATE=1 -DPRIVATE=1
        -DXNU_KERNEL_PRIVATE=1 -DMACH_KERNEL_PRIVATE=1 -DABSOLUTETIME_SCALAR_TYPE
        -DNEEDS_SCHED_CALL_T -D__PTHREAD_EXPOSE_INTERNALS__
        "-I$lp" "-I$lp/private" "-I$lp/include"
    )
    for component in "${FRAME_COMPONENTS[@]}"; do
        cflags+=("-I$frame/$component")
    done
    cflags+=("-I$XNU/EXTERNAL_HEADERS" "-isystem$sdk/usr/include")
    log "building libpthread_kern.a ($arch)"
    for f in kern_init kern_support kern_synch; do
        xcrun clang "${cflags[@]}" -o "$obj/$f.o" "$lp/kern/$f.c"
        objects+=("$obj/$f.o")
    done
    # The symbols of a kext are its own; in a static link they would be the kernel's.  pthread_kern
    # and current_uthread() are defined on both sides (bsd/pthread/pthread_shims.c,
    # bsd/kern/kern_proc.c), each pair with a meaning of its own: pthread_kext_register() hands
    # the callbacks to libpthread's pthread_kern.  Linked into one object that exports nothing
    # but the start function, the component keeps its own: the rest becomes private to it.
    printf '_pthread_start\n' >"$obj/exported_symbols"
    xcrun ld -r -arch "$arch" -o "$obj/libpthread_kern.o" "${objects[@]}" \
        -exported_symbols_list "$obj/exported_symbols"
    xcrun libtool -static -o "$KLIBS/libpthread_kern.a" "$obj/libpthread_kern.o"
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
    pthread_kernel "$arch"
    log "stage2 done: $KLIBS/libfirehose_kernel.a, $KLIBS/libpthread_kern.a"
}

case "$STAGE" in
stage1) stage1 "$@" ;;
stage2) stage2 "$@" ;;
*) usage ;;
esac
