"""Checks run against the device, plus the pure parsers they rely on.

The parsers are plain functions over ``adb`` output so they can be tested
without a device or an emulator.  Each check returns a :class:`CheckResult`
whose ``status`` is ``PASS``, ``FAIL``, ``WARN`` or ``SKIP``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from .adb import Adb, AdbError

PASS, FAIL, WARN, SKIP = "PASS", "FAIL", "WARN", "SKIP"

# Interface names a VpnService-protected tunnel usually shows up under.
_TUN_RE = re.compile(r"^\s*\d+:\s*(tun\d+|ppp\d+|ipsec\d+|vpn\d*)\b", re.MULTILINE)

# Lines worth keeping when we grep a logcat dump for app-level failures.
_CRASH_MARKERS = (
    "FATAL EXCEPTION",
    "ANR in ",
    "E AndroidRuntime",
    "signal 11 (SIGSEGV)",
)

_VPN_SERVICE_RE = re.compile(r"ServiceRecord\{[^{}]*?\b([a-z][\w]*(?:\.[a-z][\w]*)+)/([\w.$]+)\}", re.S)


@dataclass
class CheckResult:
    id: str
    title: str
    status: str
    detail: str
    evidence: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "detail": self.detail,
            "evidence": self.evidence,
        }


# --------------------------------------------------------------------------
# pure parsers
# --------------------------------------------------------------------------


def parse_tunnels(ip_link_output: str) -> list[str]:
    """Return the tunnel interfaces found in ``ip link`` output."""

    return [m.group(1) for m in _TUN_RE.finditer(ip_link_output)]


def route_device(ip_route_output: str) -> str | None:
    """Return the interface a route lookup resolved to (``dev <iface>``)."""

    match = re.search(r"\bdev\s+(\S+)", ip_route_output)
    return match.group(1) if match else None


def has_vpn_transport(dumpsys_connectivity: str) -> bool:
    return "TRANSPORT_VPN" in dumpsys_connectivity


def dns_servers(dumpsys_connectivity: str) -> list[str]:
    """Collect the DNS servers advertised by networks, in order."""

    servers: list[str] = []
    for match in re.finditer(r"DnsAddresses:\s*\[([^\]]*)\]", dumpsys_connectivity):
        for raw in match.group(1).split(","):
            addr = raw.strip().lstrip("/").strip()
            if addr and addr not in servers:
                servers.append(addr)
    return servers


def crash_lines(logcat: str) -> list[str]:
    """Keep only the logcat lines that indicate a crash or an ANR."""

    return [line for line in logcat.splitlines() if any(m in line for m in _CRASH_MARKERS)]


def service_components(dumpsys_activity_services: str) -> list[str]:
    """List the ``package/Service`` pairs declared in ``dumpsys activity services``."""

    found: list[str] = []
    for match in _VPN_SERVICE_RE.finditer(dumpsys_activity_services):
        component = f"{match.group(1)}/{match.group(2)}"
        if component not in found:
            found.append(component)
    return found


def find_text_bounds(xml: str, candidates: Iterable[str]) -> tuple[str, str] | None:
    """Find the first node whose text/content-desc matches a candidate label.

    Returns ``(label, bounds)`` where ``bounds`` is ``"[x1,y1][x2,y2]"``.
    Matching is case-insensitive and accepts a substring, because VPN apps
    rename their main button between releases and locales.
    """

    wanted = [c.lower() for c in candidates if c]
    for node in re.finditer(r"<node\b[^>]*>", xml):
        tag = node.group(0)
        for attribute in ('text="', 'content-desc="'):
            start = tag.find(attribute)
            if start == -1:
                continue
            value_start = start + len(attribute)
            value_end = tag.find('"', value_start)
            value = tag[value_start:value_end].strip().lower()
            bounds = re.search(r'bounds="(\[[^"]+\])"', tag)
            if value and bounds and any(w in value for w in wanted):
                return tag[value_start:value_end].strip(), bounds.group(1)
    return None


# --------------------------------------------------------------------------
# device checks
# --------------------------------------------------------------------------


def check_device(adb: Adb) -> CheckResult:
    try:
        model = adb.getprop("ro.product.model")
        sdk = adb.getprop("ro.build.version.sdk")
        abi = adb.getprop("ro.product.cpu.abi")
        emulator = adb.getprop("ro.kernel.qemu") == "1"
    except AdbError as exc:
        return CheckResult("DEV-01", "Device reachable", FAIL, str(exc))

    if not model:
        return CheckResult("DEV-01", "Device reachable", FAIL, "getprop vide: appareil hors ligne")

    where = "emulateur" if emulator else "appareil physique"
    return CheckResult(
        "DEV-01",
        "Device reachable",
        PASS,
        f"{model} / API {sdk} / {abi} ({where})",
        [f"ro.product.model={model}", f"ro.build.version.sdk={sdk}"],
    )


def check_app_installed(adb: Adb, package: str) -> CheckResult:
    if adb.installed(package):
        version = adb.shell(f"dumpsys package {package} | grep versionName").text
        return CheckResult(
            "APP-01",
            "Application installed",
            PASS,
            f"{package} present",
            [version] if version else [],
        )
    return CheckResult("APP-01", "Application installed", FAIL, f"{package} absent")


def check_launch(adb: Adb, package: str) -> CheckResult:
    adb.logcat_clear()
    adb.launch(package)
    adb.shell("sleep 3")
    focus = adb.focused_component()
    crashes = crash_lines(adb.logcat_dump())

    if package not in focus:
        return CheckResult(
            "APP-02",
            "Cold start shows the app",
            FAIL,
            f"au premier plan: {focus or 'inconnu'}",
            crashes,
        )
    if crashes:
        return CheckResult("APP-02", "Cold start shows the app", FAIL, "crash au demarrage", crashes)
    return CheckResult("APP-02", "Cold start shows the app", PASS, f"focus: {focus}")


# --------------------------------------------------------------------------
# tunnel checks
# --------------------------------------------------------------------------


def check_tunnel(adb: Adb) -> CheckResult:
    links = adb.shell("ip -o link show").stdout
    tunnels = parse_tunnels(links)
    if tunnels:
        return CheckResult(
            "VPN-01",
            "Tunnel interface exists",
            PASS,
            f"interfaces: {', '.join(tunnels)}",
            [f"ip -o link show -> {', '.join(tunnels)}"],
        )
    return CheckResult("VPN-01", "Tunnel interface exists", FAIL, "aucune interface tun/ppp")


def check_routing(adb: Adb) -> CheckResult:
    route = adb.shell("ip route get 8.8.8.8").stdout.strip()
    iface = route_device(route)
    if not iface:
        return CheckResult("VPN-02", "Default route uses the tunnel", FAIL, "route illisible", [route])

    tunnels = parse_tunnels(adb.shell("ip -o link show").stdout)
    if iface in tunnels:
        return CheckResult("VPN-02", "Default route uses the tunnel", PASS, f"8.8.8.8 via {iface}", [route])
    return CheckResult(
        "VPN-02",
        "Default route uses the tunnel",
        FAIL,
        f"8.8.8.8 sort par {iface} (tunnel: {', '.join(tunnels) or 'aucun'})",
        [route],
    )


def check_dns(adb: Adb) -> CheckResult:
    dump = adb.dumpsys("connectivity")
    servers = dns_servers(dump)
    if not has_vpn_transport(dump):
        return CheckResult("VPN-03", "DNS handled by the VPN", FAIL, "aucun reseau TRANSPORT_VPN")
    if not servers:
        return CheckResult("VPN-03", "DNS handled by the VPN", WARN, "reseau VPN present, DNS non annonce")
    return CheckResult(
        "VPN-03",
        "DNS handled by the VPN",
        PASS,
        f"DNS annonces: {', '.join(servers)}",
        [f"DnsAddresses: {', '.join(servers)}"],
    )


# --------------------------------------------------------------------------
# lifecycle checks
# --------------------------------------------------------------------------


def check_survives_background(adb: Adb, package: str, seconds: int = 20) -> CheckResult:
    pid_before = adb.shell(f"pidof {package}").text
    adb.shell("input keyevent KEYCODE_HOME")
    adb.shell(f"sleep {seconds}")
    pid_after = adb.shell(f"pidof {package}").text
    tunnels = parse_tunnels(adb.shell("ip -o link show").stdout)

    if not pid_after:
        return CheckResult(
            "LIF-01",
            f"Survives {seconds}s in background",
            FAIL,
            "le processus a ete tue pendant l'arriere-plan",
            [f"pid avant={pid_before or 'n/a'}", "pid apres=vide"],
        )
    detail = f"pid {pid_before or '?'} -> {pid_after}"
    if not tunnels:
        return CheckResult(
            "LIF-01",
            f"Survives {seconds}s in background",
            FAIL,
            f"{detail}, mais le tunnel est tombe",
        )
    return CheckResult("LIF-01", f"Survives {seconds}s in background", PASS, f"{detail}, tunnel intact")


def check_rotation(adb: Adb, package: str) -> CheckResult:
    adb.shell("settings put system accelerometer_rotation 0")
    adb.logcat_clear()
    adb.shell("settings put system user_rotation 1")  # 1 = 90 deg
    adb.shell("sleep 3")
    focus_landscape = adb.focused_component()
    adb.shell("settings put system user_rotation 0")
    adb.shell("sleep 2")
    adb.shell("settings put system accelerometer_rotation 1")
    crashes = crash_lines(adb.logcat_dump())

    if crashes:
        return CheckResult("LIF-02", "Rotation does not kill the app", FAIL, "crash pendant la rotation", crashes)
    if package not in focus_landscape:
        return CheckResult(
            "LIF-02",
            "Rotation does not kill the app",
            FAIL,
            f"apres rotation: {focus_landscape or 'inconnu'}",
        )
    return CheckResult("LIF-02", "Rotation does not kill the app", PASS, "activite conservee en paysage")


def check_force_stop_teardown(adb: Adb, package: str) -> CheckResult:
    """A killed VPN app must not leave a half-open tunnel behind."""

    adb.shell(f"am force-stop {package}")
    adb.shell("sleep 3")
    tunnels = parse_tunnels(adb.shell("ip -o link show").stdout)
    route = adb.shell("ip route get 8.8.8.8").stdout.strip()
    iface = route_device(route)

    if tunnels:
        return CheckResult(
            "VPN-04",
            "Force-stop tears the tunnel down",
            FAIL,
            f"tunnel encore present apres arret force: {', '.join(tunnels)}",
            [route],
        )
    return CheckResult("VPN-04", "Force-stop tears the tunnel down", PASS, f"plus de tunnel, sortie par {iface or '?'}")
