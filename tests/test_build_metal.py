"""Build and artifact verification tests for tools/gpu/metal (ADR 0013, step 1).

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
PROBE_BIN = ROOT / "build" / "gpu" / "dtv-metal-probe"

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


def test_build_metal_help() -> None:
    res = _run(["bash", str(BUILD_SCRIPT), "--help"])
    assert res.returncode == 0, res.stderr
    assert "build-metal.sh" in res.stdout


@pytest.mark.skipif(not _has_appletvos_sdk(), reason="AppleTVOS SDK not available via xcrun")
def test_build_metal_bundle_and_probe() -> None:
    built = _run(["bash", str(BUILD_SCRIPT)])
    assert built.returncode == 0, built.stdout + built.stderr

    assert BUNDLE_BIN.is_file(), f"missing bundle executable: {BUNDLE_BIN}"
    assert BUNDLE_PLIST.is_file(), f"missing bundle Info.plist: {BUNDLE_PLIST}"
    assert PROBE_BIN.is_file(), f"missing probe executable: {PROBE_BIN}"

    # Architecture and Mach-O filetype: arm64 MH_BUNDLE and arm64 MH_EXECUTE.
    bundle_hdr = _run(["otool", "-hv", str(BUNDLE_BIN)])
    assert bundle_hdr.returncode == 0, bundle_hdr.stderr
    assert "ARM64" in bundle_hdr.stdout, bundle_hdr.stdout
    assert "BUNDLE" in bundle_hdr.stdout, bundle_hdr.stdout

    bundle_lipo = _run(["lipo", "-info", str(BUNDLE_BIN)])
    assert bundle_lipo.returncode == 0, bundle_lipo.stderr
    assert "arm64" in bundle_lipo.stdout, bundle_lipo.stdout

    probe_hdr = _run(["otool", "-hv", str(PROBE_BIN)])
    assert probe_hdr.returncode == 0, probe_hdr.stderr
    assert "ARM64" in probe_hdr.stdout, probe_hdr.stdout
    assert "EXECUTE" in probe_hdr.stdout, probe_hdr.stdout

    probe_lipo = _run(["lipo", "-info", str(PROBE_BIN)])
    assert probe_lipo.returncode == 0, probe_lipo.stderr
    assert "arm64" in probe_lipo.stdout, probe_lipo.stdout

    # DtvMetalDevice class symbol must be defined (not undefined) in the bundle.
    nm_res = _run(["nm", str(BUNDLE_BIN)])
    assert nm_res.returncode == 0, nm_res.stderr
    class_lines = [ln for ln in nm_res.stdout.splitlines() if "_OBJC_CLASS_$_DtvMetalDevice" in ln]
    assert class_lines, f"DtvMetalDevice class not found in nm output:\n{nm_res.stdout}"
    assert any(
        len(ln.split()) >= 3 and ln.split()[1] in {"S", "D", "s", "d"} for ln in class_lines
    ), f"DtvMetalDevice class is not defined in bundle: {class_lines}"

    # Only system frameworks and /usr/lib libraries may be linked.
    bundle_libs = _validate_linked_libraries(BUNDLE_BIN)
    probe_libs = _validate_linked_libraries(PROBE_BIN)
    for required in ("Foundation", "IOKit", "Metal", "libobjc", "libSystem"):
        assert any(required in lib for lib in bundle_libs), (
            f"bundle missing {required}: {bundle_libs}"
        )
        assert any(required in lib for lib in probe_libs), f"probe missing {required}: {probe_libs}"

    # Bundle Info.plist validation and required keys.
    lint = _run(["plutil", "-lint", str(BUNDLE_PLIST)])
    assert lint.returncode == 0, lint.stdout + lint.stderr
    plist_data = plistlib.loads(BUNDLE_PLIST.read_bytes())
    for key, expected in EXPECTED_PLIST.items():
        assert plist_data.get(key) == expected, (
            f"Info.plist[{key!r}] = {plist_data.get(key)!r}, expected {expected!r}"
        )

    # Both the bundle and the probe must pass ad-hoc codesign verification.
    bundle_sig = _run(["codesign", "-v", str(BUNDLE_DIR)])
    assert bundle_sig.returncode == 0, bundle_sig.stdout + bundle_sig.stderr

    probe_sig = _run(["codesign", "-v", str(PROBE_BIN)])
    assert probe_sig.returncode == 0, probe_sig.stdout + probe_sig.stderr
