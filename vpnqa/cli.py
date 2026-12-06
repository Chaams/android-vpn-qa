"""Command line entry point: ``python -m vpnqa <command>``.

Commands
--------
``doctor``   environment sanity check (adb, device, app)
``record``   capture a labelled snapshot of device state into the evidence folder
``run``      execute the automated checks and write ``junit.xml`` + ``report.md``
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .adb import Adb, AdbError, find_adb
from .checks import (
    FAIL,
    SKIP,
    CheckResult,
    check_app_installed,
    check_device,
    check_dns,
    check_force_stop_teardown,
    check_launch,
    check_routing,
    check_rotation,
    check_survives_background,
    check_tunnel,
    crash_lines,
    find_text_bounds,
    parse_tunnels,
)
from .report import to_junit, to_markdown

CONNECT_LABELS = ("start", "connect", "connecter", "demarrer", "se connecter", "turn on", "on")
CONSENT_LABELS = ("ok", "allow", "autoriser", "accepter", "continue", "je comprends")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _say(message: str) -> None:
    print(f"[vpnqa] {message}", flush=True)


def _build_adb(args) -> Adb:
    return Adb(adb_path=args.adb, serial=args.serial)


# --------------------------------------------------------------------------
# doctor
# --------------------------------------------------------------------------


def cmd_doctor(args) -> int:
    try:
        _say(f"adb: {find_adb()}")
    except AdbError as exc:
        _say(f"ECHEC {exc}")
        return 2

    adb = _build_adb(args)
    devices = adb.devices()
    if not devices:
        _say("aucun appareil vu par adb (emulateur demarre ? cable USB ?)")
        return 2

    for serial, state in devices:
        _say(f"appareil {serial} -> {state}")

    if args.serial is None and len(devices) > 1:
        _say("plusieurs appareils: rejoue avec --serial <id>")
        return 2

    result = check_device(adb)
    _say(f"{result.status} {result.id} {result.detail}")
    if args.package:
        installed = check_app_installed(adb, args.package)
        _say(f"{installed.status} {installed.id} {installed.detail}")
    return 0 if result.status != FAIL else 1


# --------------------------------------------------------------------------
# record
# --------------------------------------------------------------------------


RECORD_COMMANDS = {
    "props.txt": ["shell", "getprop"],
    "ip-link.txt": ["shell", "ip -o link show"],
    "ip-route.txt": ["shell", "ip route get 8.8.8.8"],
    "ip-rule.txt": ["shell", "ip rule show"],
    "connectivity.txt": ["shell", "dumpsys connectivity"],
    "activity-services.txt": ["shell", "dumpsys activity services"],
    "vpn-settings.txt": ["shell", "settings get secure always_on_vpn_app"],
}


def cmd_record(args) -> int:
    adb = _build_adb(args)
    out = Path(args.out) / args.label
    out.mkdir(parents=True, exist_ok=True)

    for name, command in RECORD_COMMANDS.items():
        (out / name).write_text(adb.run(*command, timeout=120).stdout, encoding="utf-8")

    logcat = adb.logcat_dump()
    (out / "logcat.txt").write_text(logcat, encoding="utf-8")
    (out / "logcat-crashes.txt").write_text("\n".join(crash_lines(logcat)), encoding="utf-8")

    try:
        xml = adb.ui_dump(out / "ui.xml")
        (out / "ui.xml").write_text(xml, encoding="utf-8")
    except AdbError as exc:
        _say(f"ui dump indisponible: {exc}")

    try:
        adb.screenshot(out / "screen.png")
    except AdbError as exc:
        _say(f"capture indisponible: {exc}")

    tunnels = parse_tunnels((out / "ip-link.txt").read_text(encoding="utf-8"))
    meta = {
        "label": args.label,
        "captured_at": _stamp(),
        "package": args.package,
        "focus": adb.focused_component(),
        "tunnels": tunnels,
        "route": (out / "ip-route.txt").read_text(encoding="utf-8").strip(),
        "crashes": len((out / "logcat-crashes.txt").read_text(encoding="utf-8").splitlines()),
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    _say(f"etat capture dans {out}")
    _say(f"tunnel: {', '.join(tunnels) or 'aucun'} | focus: {meta['focus'] or 'inconnu'}")
    return 0


# --------------------------------------------------------------------------
# connect (UI automation, best effort)
# --------------------------------------------------------------------------


def _tap_label(adb: Adb, tmp: Path, labels, what: str) -> bool:
    xml = adb.ui_dump(tmp)
    hit = find_text_bounds(xml, labels)
    if not hit:
        return False
    label, bounds = hit
    _say(f"{what}: '{label}' {bounds}")
    adb.tap_bounds(bounds)
    return True


def _connect(adb: Adb, workdir: Path, wait: int) -> bool:
    tmp = workdir / "ui.xml"
    for attempt in range(3):
        if _tap_label(adb, tmp, CONNECT_LABELS, f"bouton (essai {attempt + 1})"):
            break
        if _tap_label(adb, tmp, CONSENT_LABELS, "dialogue de consentement VPN"):
            continue
        adb.shell("sleep 2")
    else:
        _say("bouton de connexion introuvable (dump ui a verifier)")
        return False

    adb.shell("sleep 2")
    _tap_label(adb, tmp, CONSENT_LABELS, "dialogue de consentement VPN")

    deadline = time.time() + wait
    while time.time() < deadline:
        tunnels = parse_tunnels(adb.shell("ip -o link show").stdout)
        if tunnels:
            _say(f"tunnel actif: {', '.join(tunnels)}")
            return True
        time.sleep(2)
    _say(f"pas de tunnel apres {wait}s")
    return False


# --------------------------------------------------------------------------
# run
# --------------------------------------------------------------------------


def cmd_run(args) -> int:
    adb = _build_adb(args)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    results: list[CheckResult] = []

    device = check_device(adb)
    results.append(device)
    _say(f"{device.status} {device.id} {device.detail}")
    if device.status == FAIL:
        _finish(results, out, args)
        return 2

    if args.apk:
        try:
            adb.install(args.apk)
            _say(f"apk installe: {args.apk}")
        except AdbError as exc:
            results.append(CheckResult("APP-00", "APK install", FAIL, str(exc)))
            _finish(results, out, args)
            return 2

    installed = check_app_installed(adb, args.package)
    results.append(installed)
    _say(f"{installed.status} {installed.id} {installed.detail}")
    if installed.status == FAIL:
        _finish(results, out, args)
        return 2

    launch = check_launch(adb, args.package)
    results.append(launch)
    _say(f"{launch.status} {launch.id} {launch.detail}")

    connected = args.connected
    if args.connect:
        connected = _connect(adb, out, args.wait)

    if connected:
        for check in (check_tunnel, check_routing, check_dns):
            result = check(adb)
            results.append(result)
            _say(f"{result.status} {result.id} {result.detail}")

        if args.lifecycle:
            for result in (
                check_survives_background(adb, args.package, args.background_seconds),
                check_rotation(adb, args.package),
                check_force_stop_teardown(adb, args.package),
            ):
                results.append(result)
                _say(f"{result.status} {result.id} {result.detail}")
    else:
        results.append(
            CheckResult(
                "VPN-00",
                "Tunnel expected",
                SKIP,
                "relance avec --connect ou --connected une fois le VPN etabli",
            )
        )

    _finish(results, out, args)
    return 1 if any(r.status == FAIL for r in results) else 0


def _finish(results: list[CheckResult], out: Path, args) -> None:
    junit = to_junit(results, out / "junit.xml")
    markdown = to_markdown(results, out / "report.md", title=f"Campagne {args.package}")
    (out / "checks.json").write_text(
        json.dumps([r.as_dict() for r in results], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    _say(f"rapport: {markdown} | junit: {junit}")


# --------------------------------------------------------------------------
# argparse
# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vpnqa", description="QA harness for an Android VPN app.")
    parser.add_argument("--adb", help="chemin vers adb")
    parser.add_argument("--serial", help="id de l'appareil (adb devices)")
    sub = parser.add_subparsers(dest="command", required=True)

    doctor = sub.add_parser("doctor", help="verifie adb, l'appareil et l'app")
    doctor.add_argument("--package")
    doctor.set_defaults(func=cmd_doctor)

    record = sub.add_parser("record", help="capture un instantane dans le dossier de preuves")
    record.add_argument("--label", required=True, help="nom du sous-dossier, ex: 03-tunnel-up")
    record.add_argument("--out", default="evidence/run", help="dossier de campagne")
    record.add_argument("--package", default=None)
    record.set_defaults(func=cmd_record)

    run = sub.add_parser("run", help="execute les checks automatises")
    run.add_argument("--package", required=True)
    run.add_argument("--apk", help="installe cet apk avant les checks")
    run.add_argument("--out", default="evidence/run")
    run.add_argument("--connect", action="store_true", help="tente de cliquer le bouton de connexion")
    run.add_argument("--connected", action="store_true", help="un tunnel est deja etabli")
    run.add_argument("--wait", type=int, default=40, help="secondes d'attente du tunnel")
    run.add_argument("--lifecycle", action="store_true", help="checks arriere-plan, rotation, arret force")
    run.add_argument("--background-seconds", type=int, default=20)
    run.set_defaults(func=cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except AdbError as exc:
        _say(f"ECHEC adb: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
