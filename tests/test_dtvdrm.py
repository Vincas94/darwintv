"""Host tests for tools/gpu/dtvdrm (IOKit libdrm shim for Mesa v3d).

Compiles ``tools/gpu/dtvdrm/dtv_v3d_abi.h`` standalone in C11, compiles
``tools/gpu/dtvdrm/dtvdrm.c`` with strict warnings, and links it against
``tests/dtvdrm_host.c`` under AddressSanitizer and UndefinedBehaviorSanitizer
to verify every request/selector translation, BO mmap/munmap, framebuffer open,
sync objects, unsupported ioctl logging, and IOReturn error mapping.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DTVDRM_DIR = ROOT / "tools" / "gpu" / "dtvdrm"
DTVDRM_SRC = DTVDRM_DIR / "dtvdrm.c"
ABI_HEADER = DTVDRM_DIR / "dtv_v3d_abi.h"
MESA_UAPI = ROOT / "third_party" / "mesa" / "include" / "drm-uapi"
HOST_SOURCE = ROOT / "tests" / "dtvdrm_host.c"


def compiler() -> str:
    for name in (os.environ.get("CC"), "clang", "cc"):
        if name and shutil.which(name):
            return name
    pytest.skip("no host C compiler: install clang")


def test_dtv_v3d_abi_compiles_standalone_c11(tmp_path: Path) -> None:
    cc = compiler()
    tu = tmp_path / "abi_check.c"
    tu.write_text('#include "dtv_v3d_abi.h"\nint dtv_abi_check(void) { return 0; }\n')
    obj = tmp_path / "abi_check.o"
    built = subprocess.run(
        [
            cc,
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            f"-I{DTVDRM_DIR}",
            "-c",
            str(tu),
            "-o",
            str(obj),
        ],
        capture_output=True,
        check=False,
    )
    assert built.returncode == 0, built.stderr.decode(errors="replace")
    assert b"warning" not in built.stderr, built.stderr.decode(errors="replace")


def test_dtvdrm_translation_layer(tmp_path: Path) -> None:
    if platform.system() != "Darwin":
        pytest.skip("dtvdrm host test requires macOS (CoreFoundation/IOKit headers)")
    if not (MESA_UAPI / "v3d_drm.h").is_file():
        pytest.skip("third_party/mesa not fetched: run scripts/fetch-mesa.sh")

    cc = compiler()

    # Compile dtvdrm.c alone with strict warnings.
    obj = tmp_path / "dtvdrm.o"
    built = subprocess.run(
        [
            cc,
            "-std=c11",
            "-O1",
            "-g",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-DDTVDRM_TEST",
            f"-I{DTVDRM_DIR}",
            f"-I{MESA_UAPI}",
            "-c",
            str(DTVDRM_SRC),
            "-o",
            str(obj),
        ],
        capture_output=True,
        check=False,
    )
    assert built.returncode == 0, built.stderr.decode(errors="replace")
    assert b"warning" not in built.stderr, built.stderr.decode(errors="replace")

    # Build and run the host harness under ASan + UBSan.
    binary = tmp_path / "dtvdrm_host"
    linked = subprocess.run(
        [
            cc,
            "-std=c11",
            "-O1",
            "-g",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fsanitize=address,undefined",
            "-fno-sanitize-recover=all",
            "-DDTVDRM_TEST",
            f"-I{DTVDRM_DIR}",
            f"-I{MESA_UAPI}",
            str(DTVDRM_SRC),
            str(HOST_SOURCE),
            "-framework",
            "IOKit",
            "-framework",
            "CoreFoundation",
            "-o",
            str(binary),
        ],
        capture_output=True,
        check=False,
    )
    assert linked.returncode == 0, linked.stderr.decode(errors="replace")

    ran = subprocess.run([str(binary)], capture_output=True, check=False)
    stdout = ran.stdout.decode(errors="replace")
    stderr = ran.stderr.decode(errors="replace")
    assert ran.returncode == 0, stdout + stderr

    lines = stdout.splitlines()
    assert lines, "host harness printed nothing"
    match = re.fullmatch(r"(\d+) checks, 0 failed", lines[-1])
    assert match is not None, lines[-10:]
    checks = int(match.group(1))
    assert checks >= 40, checks

    # Unsupported ioctl request was called twice; must be logged to stderr once.
    unsupported_lines = [ln for ln in stderr.splitlines() if "unsupported ioctl request" in ln]
    assert len(unsupported_lines) == 1, stderr
