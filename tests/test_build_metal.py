"""Build and artifact verification tests for tools/gpu/metal (ADR 0013, steps 1 and 2).

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = ROOT / "scripts" / "build-metal.sh"
BUNDLE_DIR = ROOT / "build" / "gpu" / "metal" / "DtvMetal.bundle"
BUNDLE_BIN = BUNDLE_DIR / "DtvMetal"
BUNDLE_PLIST = BUNDLE_DIR / "Info.plist"
TRIANGLE_METALLIB = ROOT / "build" / "gpu" / "metal" / "triangle.metallib"
PROBE_BIN = ROOT / "build" / "gpu" / "dtv-metal-probe"
TRIANGLE_BIN = ROOT / "build" / "gpu" / "dtv-metal-triangle"

ALLOWED_FRAMEWORKS = {
    "CoreFoundation",
    "Foundation",
    "IOKit",
    "IOSurface",
    "Metal",
}
ALLOWED_USRLIBS = {
    "libobjc",
    "libSystem",
}
EXPECTED_PLIST = {
    "CFBundleExecutable": "DtvMetal",
    "CFBundleIdentifier": "com.darwintv.metal",
    "CFBundlePackageType": "BNDL",
    "CFBundleName": "DtvMetal",
    "NSPrincipalClass": "DtvMetalDevice",
    "CFBundleSupportedPlatforms": ["AppleTVOS"],
    "MinimumOSVersion": "16.0",
}
EXPECTED_DEVICE_CLASSES = (
    "DtvMetalDevice",
    "DtvMetalBuffer",
    "DtvMetalTexture",
    "DtvMetalSampler",
    "DtvMetalDepthStencilState",
    "DtvMetalComputePipeline",
    "DtvMetalRenderPipeline",
    "DtvMetalCommandQueue",
    "DtvMetalCommandBuffer",
    "DtvMetalRenderEncoder",
    "DtvMetalComputeEncoder",
    "DtvMetalBlitEncoder",
    "DtvMetalArgumentEncoder",
)


def _has_appletvos_sdk() -> bool:
    if not shutil.which("xcrun"):
        return False
    res = subprocess.run(
        ["xcrun", "--sdk", "appletvos", "--show-sdk-path"],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.returncode == 0 and bool(res.stdout.strip())


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)


def _linked_libraries(binary: Path) -> list[str]:
    res = _run(["otool", "-L", str(binary)])
    assert res.returncode == 0, res.stderr
    libs: list[str] = []
    for line in res.stdout.splitlines()[1:]:
        stripped = line.strip()
        if not stripped:
            continue
        libs.append(stripped.split(" (", 1)[0])
    return libs


def _validate_linked_libraries(binary: Path) -> list[str]:
    libs = _linked_libraries(binary)
    assert libs, f"no linked libraries reported by otool -L for {binary}"
    for lib in libs:
        assert "libdtv-air" not in lib, f"libdtv-air.dylib must be dlopen'd, not linked: {lib}"
        if lib.startswith("/System/Library/Frameworks/"):
            rest = lib.removeprefix("/System/Library/Frameworks/")
            fw_dir = rest.split("/", 1)[0]
            assert fw_dir.endswith(".framework"), f"unexpected framework path: {lib}"
            fw_name = fw_dir.removesuffix(".framework")
            assert fw_name in ALLOWED_FRAMEWORKS, f"disallowed framework {fw_name}: {lib}"
        elif lib.startswith("/usr/lib/"):
            base = Path(lib).name
            stem = base.split(".", 1)[0]
            assert stem in ALLOWED_USRLIBS, f"disallowed /usr/lib library {base}: {lib}"
        else:
            pytest.fail(f"library outside /System/Library/Frameworks/* and /usr/lib/*: {lib}")
    return libs


def _assert_macho(binary: Path, filetype: str) -> None:
    hdr = _run(["otool", "-hv", str(binary)])
    assert hdr.returncode == 0, hdr.stderr
    assert "ARM64" in hdr.stdout, hdr.stdout
    assert filetype in hdr.stdout, hdr.stdout

    lipo = _run(["lipo", "-info", str(binary)])
    assert lipo.returncode == 0, lipo.stderr
    assert "arm64" in lipo.stdout, lipo.stdout


def test_build_metal_help() -> None:
    res = _run(["bash", str(BUILD_SCRIPT), "--help"])
    assert res.returncode == 0, res.stderr
    assert "build-metal.sh" in res.stdout


@pytest.mark.skipif(not _has_appletvos_sdk(), reason="AppleTVOS SDK not available via xcrun")
def test_build_metal_bundle_probe_and_triangle() -> None:
    built = _run(["bash", str(BUILD_SCRIPT)])
    assert built.returncode == 0, built.stdout + built.stderr

    assert BUNDLE_BIN.is_file(), f"missing bundle executable: {BUNDLE_BIN}"
    assert BUNDLE_PLIST.is_file(), f"missing bundle Info.plist: {BUNDLE_PLIST}"
    assert PROBE_BIN.is_file(), f"missing probe executable: {PROBE_BIN}"
    assert TRIANGLE_BIN.is_file(), f"missing triangle executable: {TRIANGLE_BIN}"
    assert TRIANGLE_METALLIB.is_file(), f"missing triangle metallib: {TRIANGLE_METALLIB}"

    # Architecture and Mach-O filetype: arm64 MH_BUNDLE and arm64 MH_EXECUTE.
    _assert_macho(BUNDLE_BIN, "BUNDLE")
    _assert_macho(PROBE_BIN, "EXECUTE")
    _assert_macho(TRIANGLE_BIN, "EXECUTE")

    # DtvMetal* classes must be defined (not undefined) in the bundle.
    nm_res = _run(["nm", str(BUNDLE_BIN)])
    assert nm_res.returncode == 0, nm_res.stderr
    nm_lines = nm_res.stdout.splitlines()
    for cls in EXPECTED_DEVICE_CLASSES:
        sym = f"_OBJC_CLASS_$_{cls}"
        class_lines = [ln for ln in nm_lines if sym in ln]
        assert class_lines, f"{cls} class not found in nm output"
        assert any(
            len(ln.split()) >= 3 and ln.split()[1] in {"S", "D", "s", "d"} for ln in class_lines
        ), f"{cls} class is not defined in bundle: {class_lines}"

    # libdtv-air.dylib must be dlopen'd only: no undefined rwa_* symbols.
    nm_undef = _run(["nm", "-u", str(BUNDLE_BIN)])
    assert nm_undef.returncode == 0, nm_undef.stderr
    rwa_undef = [ln for ln in nm_undef.stdout.splitlines() if "_rwa_" in ln]
    assert not rwa_undef, f"bundle has undefined rwa_* symbols (must dlopen): {rwa_undef}"

    # Only system frameworks and /usr/lib libraries may be linked.
    bundle_libs = _validate_linked_libraries(BUNDLE_BIN)
    probe_libs = _validate_linked_libraries(PROBE_BIN)
    triangle_libs = _validate_linked_libraries(TRIANGLE_BIN)

    for required in ("Foundation", "IOKit", "IOSurface", "Metal", "libobjc", "libSystem"):
        assert any(required in lib for lib in bundle_libs), (
            f"bundle missing {required}: {bundle_libs}"
        )
    for required in ("Foundation", "IOKit", "Metal", "libobjc", "libSystem"):
        assert any(required in lib for lib in probe_libs), f"probe missing {required}: {probe_libs}"
    for required in ("Foundation", "Metal", "libobjc", "libSystem"):
        assert any(required in lib for lib in triangle_libs), (
            f"triangle missing {required}: {triangle_libs}"
        )

    # Bundle Info.plist validation and required keys.
    lint = _run(["plutil", "-lint", str(BUNDLE_PLIST)])
    assert lint.returncode == 0, lint.stdout + lint.stderr
    plist_data = plistlib.loads(BUNDLE_PLIST.read_bytes())
    for key, expected in EXPECTED_PLIST.items():
        assert plist_data.get(key) == expected, (
            f"Info.plist[{key!r}] = {plist_data.get(key)!r}, expected {expected!r}"
        )

    # Triangle metallib must begin with the MTLB magic header.
    metallib_bytes = TRIANGLE_METALLIB.read_bytes()
    assert len(metallib_bytes) >= 16, f"triangle.metallib unexpectedly short: {len(metallib_bytes)}"
    assert metallib_bytes[:4] == b"MTLB", (
        f"triangle.metallib magic = {metallib_bytes[:4]!r}, expected b'MTLB'"
    )

    # Bundle, probe, and triangle binary must pass ad-hoc codesign verification.
    for target in (BUNDLE_DIR, PROBE_BIN, TRIANGLE_BIN):
        sig = _run(["codesign", "-v", str(target)])
        assert sig.returncode == 0, f"codesign failed for {target}: {sig.stdout}{sig.stderr}"
