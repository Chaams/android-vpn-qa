"""Deliver the campaign results as JUnit XML and as a Markdown table."""

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

from .checks import FAIL, PASS, SKIP, WARN, CheckResult

_STATUS_ORDER = {FAIL: 0, WARN: 1, PASS: 2, SKIP: 3}


def to_junit(results: list[CheckResult], path: str | Path, suite_name: str = "android-vpn-qa") -> Path:
    """Write a JUnit report; CI readers see FAIL as a failure and WARN as skipped."""

    failures = sum(1 for r in results if r.status == FAIL)
    skipped = sum(1 for r in results if r.status in (WARN, SKIP))

    suite = ET.Element(
        "testsuite",
        {
            "name": suite_name,
            "tests": str(len(results)),
            "failures": str(failures),
            "errors": "0",
            "skipped": str(skipped),
        },
    )

    for result in results:
        case = ET.SubElement(
            suite,
            "testcase",
            {"classname": "vpnqa.checks", "name": f"{result.id} {result.title}"},
        )
        body = result.detail
        if result.evidence:
            body += "\n\n" + "\n".join(result.evidence)
        if result.status == FAIL:
            ET.SubElement(case, "failure", {"message": result.detail}).text = body
        elif result.status in (WARN, SKIP):
            ET.SubElement(case, "skipped", {"message": result.detail})

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(suite, space="  ")
    ET.ElementTree(suite).write(target, encoding="utf-8", xml_declaration=True)
    return target


def to_markdown(results: list[CheckResult], path: str | Path, title: str = "Campaign results") -> Path:
    ordered = sorted(results, key=lambda r: (_STATUS_ORDER.get(r.status, 9), r.id))
    lines = [f"# {title}", "", "| Statut | ID | Verification | Detail |", "| --- | --- | --- | --- |"]
    for r in ordered:
        detail = r.detail.replace("|", "\\|")
        lines.append(f"| {r.status} | {r.id} | {r.title} | {detail} |")

    counts = {status: sum(1 for r in results if r.status == status) for status in (PASS, FAIL, WARN, SKIP)}
    lines += [
        "",
        "**Total**: {total} — {pass_} PASS, {fail} FAIL, {warn} WARN, {skip} SKIP".format(
            total=len(results),
            pass_=counts[PASS],
            fail=counts[FAIL],
            warn=counts[WARN],
            skip=counts[SKIP],
        ),
        "",
    ]

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target
