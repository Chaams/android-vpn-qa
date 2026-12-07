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
    extract_ip,
    find_text_bounds,
    parse_tunnels,
)
from .report import to_junit, to_markdown

CONNECT_LABELS = ("start", "connect", "connecter", "demarrer", "turn on")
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
    "ip-addr.txt": ["shell", "ip addr"],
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

    logcat = adb.logcat_dump(lines=3000)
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

    tunnels = parse_tunnels((out / "ip-addr.txt").read_text(encoding="utf-8"))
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
        tunnels = parse_tunnels(adb.shell("ip addr").stdout)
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
# egress (public IP leak check)
# --------------------------------------------------------------------------


EGRESS_HOST = "ifconfig.me"
EGRESS_FALLBACKS = ("checkip.amazonaws.com", "api.ipify.org")
EGRESS_REMOTE = "/data/local/tmp/vpnqa-requete.txt"


def read_egress(adb: Adb, workdir: Path, hosts: tuple[str, ...] | None = None, timeout: int = 10,
                attempts: int = 3) -> dict:
    """Ask a plain-HTTP service which IP the device appears from.

    ``curl`` is not installed on the emulator images, but ``toybox nc`` is.
    The request is pushed as a file so no shell quoting can corrupt the CRLF.
    Public echo services answer with an empty body from time to time, so the
    call is retried on a fallback host before giving up.
    """

    hosts = hosts or (EGRESS_HOST, *EGRESS_FALLBACKS)
    request = workdir / "requete-http.txt"
    request.parent.mkdir(parents=True, exist_ok=True)

    data: dict = {"timestamp": _stamp(), "attempts": 0, "host": "", "ip": None, "raw": ""}
    for attempt in range(attempts):
        host = hosts[attempt % len(hosts)]
        data["host"] = host
        data["attempts"] = attempt + 1
        request.write_text(
            f"GET / HTTP/1.0\r\nHost: {host}\r\nUser-Agent: vpnqa\r\n\r\n",
            encoding="utf-8",
            newline="",
        )
        adb.run("push", str(request), EGRESS_REMOTE, check=True)
        raw = adb.shell(f"toybox nc -w {timeout} {host} 80 < {EGRESS_REMOTE}", timeout=timeout + 20).stdout
        data["raw"] = raw.replace("\r\n", "\n").strip()
        data["ip"] = extract_ip(raw)
        if data["ip"]:
            break
        time.sleep(2)

    data["route"] = adb.shell("ip route get 1.1.1.1").text
    data["tunnels"] = parse_tunnels(adb.shell("ip addr").stdout)
    return data


def format_egress(data: dict) -> str:
    lines = [
        f"timestamp: {data['timestamp']}",
        f"host: {data['host']} (tentative {data.get('attempts', 1)})",
        f"route: {data['route']}",
        f"tunnels: {', '.join(data['tunnels']) or 'aucun'}",
        f"ip: {data['ip'] or 'inconnue'}",
    ]
    if data.get("raw"):
        lines += ["", "reponse brute:", data["raw"]]
    return "\n".join(lines) + "\n"


def cmd_egress(args) -> int:
    adb = _build_adb(args)
    workdir = Path(args.out).parent if args.out else Path("evidence")
    data = read_egress(adb, workdir, timeout=args.timeout)
    text = format_egress(data)

    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    print(text)
    return 0 if data["ip"] else 1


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

    egress = sub.add_parser("egress", help="verifie l'IP publique de sortie (fuite)")
    egress.add_argument("--out", help="fichier de preuve a ecrire")
    egress.add_argument("--timeout", type=int, default=10)
    egress.set_defaults(func=cmd_egress)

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
