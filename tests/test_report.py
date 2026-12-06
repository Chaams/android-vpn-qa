from __future__ import annotations

from xml.etree import ElementTree as ET

from vpnqa.checks import FAIL, PASS, SKIP, WARN, CheckResult
from vpnqa.report import to_junit, to_markdown


def _results() -> list[CheckResult]:
    return [
        CheckResult("DEV-01", "Device reachable", PASS, "Pixel / API 34"),
        CheckResult("VPN-02", "Default route uses the tunnel", FAIL, "sort par wlan0", ["8.8.8.8 dev wlan0"]),
        CheckResult("VPN-03", "DNS handled by the VPN", WARN, "DNS non annonce"),
        CheckResult("VPN-00", "Tunnel expected", SKIP, "non connecte"),
    ]


def test_junit_counts_every_status(tmp_path):
    path = to_junit(_results(), tmp_path / "junit.xml")
    suite = ET.parse(path).getroot()

    assert suite.get("tests") == "4"
    assert suite.get("failures") == "1"
    assert suite.get("skipped") == "2"
    assert suite.get("errors") == "0"

    failure = suite.find(".//failure")
    assert failure is not None
    assert "wlan0" in failure.text


def test_junit_has_one_testcase_per_check(tmp_path):
    suite = ET.parse(to_junit(_results(), tmp_path / "junit.xml")).getroot()
    names = [case.get("name") for case in suite.findall("testcase")]
    assert names == [
        "DEV-01 Device reachable",
        "VPN-02 Default route uses the tunnel",
        "VPN-03 DNS handled by the VPN",
        "VPN-00 Tunnel expected",
    ]


def test_markdown_puts_failures_first_and_counts(tmp_path):
    path = to_markdown(_results(), tmp_path / "report.md", title="Campagne test")
    text = path.read_text(encoding="utf-8")

    assert text.startswith("# Campagne test")
    rows = [line for line in text.splitlines() if line.startswith("| ")]
    assert "VPN-02" in rows[2]
    assert "| 4 " in text or "4 — 1 PASS, 1 FAIL, 1 WARN, 1 SKIP" in text


def test_markdown_escapes_pipes_in_details(tmp_path):
    result = CheckResult("X-01", "Pipe", FAIL, "a | b")
    text = to_markdown([result], tmp_path / "report.md").read_text(encoding="utf-8")
    assert "a \\| b" in text
