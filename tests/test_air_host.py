"""Host softpipe tests for libdtv-air via build/gpu/host/air_metal_test.

Runs the already-built host softpipe test harness (`RWA_SOFTWARE=1`) and skips
when the host build is absent so `make check` stays fast.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOST_DIR = ROOT / "build" / "gpu" / "host"
HOST_TEST_BIN = HOST_DIR / "air_metal_test"
HOST_DYLIB = HOST_DIR / "libdtv-air.dylib"
FIXTURE_DIR = ROOT / "tools" / "gpu" / "air" / "tests"

BUILD_HINT = "host air_metal_test not built; run: bash scripts/build-mesa.sh --host"


def _find_llvm_as() -> str | None:
    found = shutil.which("llvm-as")
    if found:
        return found
    for candidate in (
        Path("/opt/homebrew/opt/llvm/bin/llvm-as"),
        Path("/opt/homebrew/opt/llvm@22/bin/llvm-as"),
        Path("/usr/local/opt/llvm/bin/llvm-as"),
    ):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    opt_root = Path("/opt/homebrew/opt")
    if opt_root.is_dir():
        for p in sorted(opt_root.glob("llvm@*/bin/llvm-as"), reverse=True):
            if p.is_file() and os.access(p, os.X_OK):
                return str(p)
    return None


def _run_air_test(args: list[str], *, software: bool = True) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["RWA_SOFTWARE"] = "1" if software else "0"
    return subprocess.run(
        [str(HOST_TEST_BIN), *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _assemble(llvm_as: str, name: str, out_dir: Path) -> str:
    src = FIXTURE_DIR / f"{name}.ll"
    assert src.is_file(), f"missing AIR test fixture: {src}"
    dst = out_dir / f"{name}.bc"
    res = subprocess.run(
        [llvm_as, "-o", str(dst), str(src)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert res.returncode == 0, f"llvm-as failed on {src.name}:\n{res.stderr}"
    return str(dst)


pytestmark = pytest.mark.skipif(not HOST_TEST_BIN.is_file(), reason=BUILD_HINT)


@pytest.fixture(scope="module")
def llvm_as_bin() -> str:
    tool = _find_llvm_as()
    if tool is None:
        pytest.skip("llvm-as not found in PATH or /opt/homebrew/opt/llvm*")
    return tool


def test_host_dylib_exists_and_exports_rwa_symbols() -> None:
    assert HOST_DYLIB.is_file(), f"missing host dylib: {HOST_DYLIB}"
    res = subprocess.run(
        ["nm", "-gU", str(HOST_DYLIB)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    exported = [ln for ln in res.stdout.splitlines() if ln.strip()]
    rwa_syms = [ln for ln in exported if " _rwa_" in ln]
    assert len(rwa_syms) >= 40, f"expected >= 40 _rwa_ symbols, got {len(rwa_syms)}"
    assert len(exported) == len(rwa_syms), (
        f"unexpected non-rwa exported symbols: {[s for s in exported if ' _rwa_' not in s]}"
    )


def test_air_host_refuses_gpu_without_software_flag() -> None:
    res = _run_air_test(["--surface"], software=False)
    out = res.stdout + res.stderr
    assert res.returncode != 0, out
    assert "this build of the library has no GPU driver in it" in out, out


def test_air_host_surface_sweep() -> None:
    res = _run_air_test(["--surface"])
    out = res.stdout + res.stderr
    assert res.returncode == 0, out
    assert "surface sweep on softpipe" in out, out
    assert "surface sweep: 0 answers wrong" in out, out


def test_air_host_argbuf_checks(llvm_as_bin: str, tmp_path: Path) -> None:
    bc_set = _assemble(llvm_as_bin, "argbuf_set", tmp_path)
    bc_direct = _assemble(llvm_as_bin, "argbuf_direct", tmp_path)

    refl = _run_air_test(["--argbufs", bc_set])
    refl_out = refl.stdout + refl.stderr
    assert refl.returncode == 0, refl_out
    assert "encodedLength 40" in refl_out, refl_out
    assert "5 members" in refl_out, refl_out

    res = _run_air_test(["--draw-argbuf", bc_set, bc_direct])
    out = res.stdout + res.stderr
    assert res.returncode == 0, out
    assert "draw-argbuf: 0 of 20 checks failed" in out, out


def test_air_host_blend_checks(llvm_as_bin: str, tmp_path: Path) -> None:
    bc = _assemble(llvm_as_bin, "sample2d", tmp_path)
    res = _run_air_test(["--draw-blend", bc, "sample2d"])
    out = res.stdout + res.stderr
    assert res.returncode == 0, out
    assert "25 cases drawn: 25 gave the arithmetic exactly, 0 did not" in out, out
    assert "9 of 9 cases that must be refused were refused by name, 0 were not" in out, out


def test_air_host_pixel_format_probes(llvm_as_bin: str, tmp_path: Path) -> None:
    bc = _assemble(llvm_as_bin, "sample2d", tmp_path)
    res = _run_air_test(["--pixel-formats", bc, "sample2d"])
    out = res.stdout + res.stderr
    assert res.returncode == 0, out
    assert (
        "38 probes over 6 packed formats: 38 put the field in the channel "
        "the reading says, 0 did not, 0 could not be drawn"
    ) in out, out


def test_air_host_depth_and_stencil(llvm_as_bin: str, tmp_path: Path) -> None:
    bc = _assemble(llvm_as_bin, "bufcolor", tmp_path)
    res = _run_air_test(["--draw-depth", bc, "bufcolor", "125", "260"])
    out = res.stdout + res.stderr
    assert res.returncode == 0, out
    assert "DEPTH TESTING DISCARDS" in out, out
    assert "THE STENCIL TEST DISCARDS AND THE STENCIL WRITE LANDS" in out, out


def test_air_host_indexed_draw(llvm_as_bin: str, tmp_path: Path) -> None:
    bc = _assemble(llvm_as_bin, "rt2uint", tmp_path)
    res = _run_air_test(["--draw-index", bc, "rt2uint"])
    out = res.stdout + res.stderr
    assert res.returncode == 0, out
    assert "INDEXED DRAWING READS THE INDICES" in out, out


def test_air_host_fragment_draws(llvm_as_bin: str, tmp_path: Path) -> None:
    bc_fp = _assemble(llvm_as_bin, "fragpos", tmp_path)
    res_fp = _run_air_test(["--draw", bc_fp, "fragPos", "125"])
    out_fp = res_fp.stdout + res_fp.stderr
    assert res_fp.returncode == 0, out_fp
    assert "the pixel at (0, 0) of attachment 0 came back as:\n  0.5\n  0.5\n  0\n  1" in out_fp
    assert "the pixel at (3, 3) of attachment 0 came back as:\n  3.5\n  3.5\n  0\n  1" in out_fp

    bc_rf = _assemble(llvm_as_bin, "rast_frag", tmp_path)
    res_rf = _run_air_test(["--draw", bc_rf, "rf", "125"])
    out_rf = res_rf.stdout + res_rf.stderr
    assert res_rf.returncode == 0, out_rf
    assert "the pixel at (0, 0) of attachment 0 came back as:\n  1\n  0\n  0\n  1" in out_rf

    bc_rgb = _assemble(llvm_as_bin, "rgb9e5", tmp_path)
    res_rgb = _run_air_test(["--draw", bc_rgb, "e9", "125"])
    out_rgb = res_rgb.stdout + res_rgb.stderr
    assert res_rgb.returncode == 0, out_rgb
    assert (
        "the pixel at (0, 0) of attachment 0 came back as:\n  1\n  0.5\n  0.00390625\n"
        "  -4.59536213e-40"
    ) in out_rgb


def test_air_host_compute_dispatches(llvm_as_bin: str, tmp_path: Path) -> None:
    for fixture in ("buffer_compare", "irem"):
        bc = _assemble(llvm_as_bin, fixture, tmp_path)
        res = _run_air_test([bc])
        out = res.stdout + res.stderr
        assert res.returncode == 0, out
        assert "dispatched 1x1x1 threadgroups of 4x4x1 threads" in out, out
        assert "buffer 0 was written" in out, out
