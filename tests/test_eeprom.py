"""The gates of ``hil eeprom``: the logic is pure, the SSH calls are not exercised here."""

import pytest

from hil_tools.hilkit import eeprom
from hil_tools.hilkit.config import HilError

CHECK_OUTPUT = """\
BOOTLOADER: up to date
CURRENT: Thu 26 May 13:01:25 UTC 2026 (1779807685)
   LATEST: Thu 26 May 13:01:25 UTC 2026 (1779807685)
   RELEASE: default (/lib/firmware/raspberrypi/bootloader-2712/default)
"""
CURRENT_CONFIG = """\
[all]
BOOT_UART=1
POWER_OFF_ON_HALT=0
BOOT_ORDER=0xf461
"""


def test_parse_versions_reads_the_check_output() -> None:
    versions = eeprom.parse_versions(CHECK_OUTPUT)

    assert versions == {"status": "up to date", "current": "1779807685", "latest": "1779807685"}


def test_parse_versions_reports_what_is_missing() -> None:
    assert eeprom.parse_versions("something else\n") == {
        "status": None,
        "current": None,
        "latest": None,
    }
    assert eeprom.parse_versions("BOOTLOADER: update available\n")["status"] == "update available"


def test_plan_config_changes_only_the_boot_order_line() -> None:
    text, diff = eeprom.plan_config(CURRENT_CONFIG)

    assert text == CURRENT_CONFIG.replace("BOOT_ORDER=0xf461", "BOOT_ORDER=0xf12")
    changed = [line for line in diff if line[:1] in "+-" and line[:3] not in ("+++", "---")]
    assert changed == ["-BOOT_ORDER=0xf461", "+BOOT_ORDER=0xf12"]


def test_plan_config_appends_a_missing_boot_order() -> None:
    text, diff = eeprom.plan_config("[all]\nBOOT_UART=1\n")

    assert text.endswith("\nBOOT_ORDER=0xf12\n")
    assert [line for line in diff if line[:1] in "+-" and line[:3] not in ("+++", "---")] == [
        "+BOOT_ORDER=0xf12"
    ]


def test_plan_config_refuses_two_boot_order_lines() -> None:
    with pytest.raises(HilError):
        eeprom.plan_config("BOOT_ORDER=0xf1\nBOOT_ORDER=0xf4\n")


def test_problems_is_empty_only_for_the_installed_release() -> None:
    versions = eeprom.parse_versions(CHECK_OUTPUT)

    assert eeprom.problems(versions, pending=False, expected="1779807685") == []


def test_problems_lists_every_reason_to_refuse() -> None:
    available = eeprom.parse_versions(CHECK_OUTPUT.replace("up to date", "update available"))

    assert any(
        "another bootloader release" in p for p in eeprom.problems(available, False, "1779807685")
    )
    assert eeprom.problems(versions := eeprom.parse_versions(CHECK_OUTPUT), True, "1779807685") == [
        "an EEPROM update is already pending on the boot partition"
    ]
    other = eeprom.problems(versions, False, "1779807699")
    assert len(other) == 2  # current and latest both differ from the expected build
    assert all("not 1779807699" in p for p in other)
