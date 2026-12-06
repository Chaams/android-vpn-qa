from __future__ import annotations

import json
from types import SimpleNamespace

from conftest import FakeAdb

from vpnqa import cli
from vpnqa.checks import FAIL, PASS, CheckResult


def test_doctor_stops_when_no_device_is_attached(monkeypatch, capsys):
    fake = FakeAdb({"devices": (0, "List of devices attached\n\n")})
    monkeypatch.setattr(cli, "find_adb", lambda: "adb-fake")
    monkeypatch.setattr(cli, "_build_adb", lambda args: fake)

    assert cli.main(["doctor"]) == 2
    assert "aucun appareil" in capsys.readouterr().out


def test_doctor_names_the_only_device_and_its_api(monkeypatch, capsys):
    fake = FakeAdb(
        {
            "devices": (0, "List of devices attached\nemulator-5554\tdevice\n"),
            "getprop ro.product.model": (0, "sdk_gphone64_x86_64"),
            "getprop ro.build.version.sdk": (0, "34"),
            "getprop ro.product.cpu.abi": (0, "x86_64"),
            "getprop ro.kernel.qemu": (0, "1"),
        }
    )
    monkeypatch.setattr(cli, "find_adb", lambda: "adb-fake")
    monkeypatch.setattr(cli, "_build_adb", lambda args: fake)

    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "emulator-5554" in out
    assert "API 34" in out


def test_doctor_refuses_to_guess_between_two_devices(monkeypatch, capsys):
    fake = FakeAdb({"devices": (0, "List of devices attached\nA\tdevice\nB\tdevice\n")})
    monkeypatch.setattr(cli, "find_adb", lambda: "adb-fake")
    monkeypatch.setattr(cli, "_build_adb", lambda args: fake)

    assert cli.main(["doctor"]) == 2
    assert "--serial" in capsys.readouterr().out


def test_finish_writes_junit_markdown_and_json(tmp_path, capsys):
    results = [
        CheckResult("DEV-01", "Device reachable", PASS, "ok"),
        CheckResult("VPN-02", "Route", FAIL, "sort par wlan0"),
    ]
    args = SimpleNamespace(package="com.psiphon3")

    cli._finish(results, tmp_path, args)

    assert (tmp_path / "junit.xml").is_file()
    assert (tmp_path / "report.md").is_file()
    payload = json.loads((tmp_path / "checks.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in payload] == ["DEV-01", "VPN-02"]
    assert "rapport:" in capsys.readouterr().out
