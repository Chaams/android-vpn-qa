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

_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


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
    """True when the dump contains a VPN network agent.

    The wording differs between Android releases: ``ni{VPN CONNECTED`` on
    API 30+, ``Transports: VPN`` in capability descriptors, and the older
    ``TRANSPORT_VPN`` constant.  ``NOT_VPN`` and ``IS_VPN`` in the score
    must not match, hence the word boundaries.
    """

    return bool(re.search(r"ni\{VPN\b|\bTRANSPORT_VPN\b|Transports:[^\]]*\bVPN\b", dumpsys_connectivity))


def _network_agents(dumpsys_connectivity: str) -> list[str]:
    """Split the dump into one chunk per ``NetworkAgentInfo``."""

    chunks = re.split(r"(?=NetworkAgentInfo\{network\{)", dumpsys_connectivity)
    return [chunk for chunk in chunks if chunk.startswith("NetworkAgentInfo{network{")]


def vpn_dns_servers(dumpsys_connectivity: str) -> list[str]:
    """DNS servers announced by the VPN network only."""

    for agent in _network_agents(dumpsys_connectivity):
        if re.search(r"ni\{VPN\b", agent) or re.search(r"Transports:[^\]]*\bVPN\b", agent):
            servers: list[str] = []
            for match in re.finditer(r"DnsAddresses:\s*\[([^\]]*)\]", agent):
                for raw in match.group(1).split(","):
                    addr = raw.strip().lstrip("/").strip()
                    if addr and addr not in servers:
                        servers.append(addr)
            return servers
    return []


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


def extract_ip(http_response: str) -> str | None:
    """Return the public IP found in a plain-HTTP response body.

    ``checkip.amazonaws.com`` answers with the bare address, while
    ``ifconfig.me`` returns an HTML table containing
    ``"forwarded":"51.159.197.229,...``.  Both shapes are handled, and the
    fallback scans the last non-empty line.
    """

    forwarded = re.search(
        r'forwarded(?:&quot;|")?\s*:\s*(?:&quot;|")?((?:\d{1,3}\.){3}\d{1,3})',
        http_response,
    )
    if forwarded:
        return forwarded.group(1)

    for line in reversed(http_response.splitlines()):
        line = line.strip()
        if not line:
            continue
        match = _IPV4_RE.search(line)
        if match:
            return match.group(0)
    return None


def service_components(dumpsys_activity_services: str) -> list[str]:
    """List the ``package/Service`` pairs declared in ``dumpsys activity services``."""

    found: list[str] = []
    for match in _VPN_SERVICE_RE.finditer(dumpsys_activity_services):
        component = f"{match.group(1)}/{match.group(2)}"
        if component not in found:
            found.append(component)
    return found


def find_text_bounds(xml: str, candidates: Iterable[str]) -> tuple[str, str] | None:
    """Find the best node among those whose text/content-desc matches a label.

    Returns ``(label, bounds)`` where ``bounds`` is ``"[x1,y1][x2,y2]"``.
    Matching is case-insensitive and accepts a substring, because VPN apps
    rename their main button between releases and locales.  An exact match
    always wins over a substring, and the shortest substring wins over a
    longer one: tapping "Allow" must not hit the title "Allow Psiphon to
    send you notifications?".
    """

    wanted = [c.strip().lower() for c in candidates if c and c.strip()]
    best: tuple[int, int, str, str] | None = None

    for node in re.finditer(r"<node\b[^>]*>", xml):
        tag = node.group(0)
        for attribute in ('text="', 'content-desc="'):
            start = tag.find(attribute)
            if start == -1:
                continue
            value_start = start + len(attribute)
            value_end = tag.find('"', value_start)
            raw = tag[value_start:value_end].strip()
            value = raw.lower()
            bounds = re.search(r'bounds="(\[[^"]+\])"', tag)
            if not raw or not bounds:
                continue

            for needle in wanted:
                if needle not in value:
                    continue
                exact = 0 if value == needle else 1
                score = (exact, len(value))
                if best is None or score < best[:2]:
                    best = (exact, len(value), raw, bounds.group(1))
                break

    return (best[2], best[3]) if best else None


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
    links = adb.shell("ip addr").stdout
    tunnels = parse_tunnels(links)
    if tunnels:
        return CheckResult(
            "VPN-01",
            "Tunnel interface exists",
            PASS,
            f"interfaces: {', '.join(tunnels)}",
            [f"ip addr -> {', '.join(tunnels)}"],
        )
    return CheckResult("VPN-01", "Tunnel interface exists", FAIL, "aucune interface tun/ppp")


def check_routing(adb: Adb) -> CheckResult:
    route = adb.shell("ip route get 8.8.8.8").stdout.strip()
    iface = route_device(route)
    if not iface:
        return CheckResult("VPN-02", "Default route uses the tunnel", FAIL, "route illisible", [route])

    tunnels = parse_tunnels(adb.shell("ip addr").stdout)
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
    servers = vpn_dns_servers(dump)
    if not has_vpn_transport(dump):
        return CheckResult("VPN-03", "DNS handled by the VPN", FAIL, "aucun agent reseau VPN dans dumpsys connectivity")
    if not servers:
        return CheckResult("VPN-03", "DNS handled by the VPN", WARN, "agent VPN present, aucun DNS annonce")
    return CheckResult(
        "VPN-03",
        "DNS handled by the VPN",
        PASS,
        f"DNS du reseau VPN: {', '.join(servers)}",
        [f"DnsAddresses (agent VPN): {', '.join(servers)}"],
    )


# --------------------------------------------------------------------------
# lifecycle checks
# --------------------------------------------------------------------------


def check_survives_background(adb: Adb, package: str, seconds: int = 20) -> CheckResult:
    pid_before = adb.shell(f"pidof {package}").text
    adb.shell("input keyevent KEYCODE_HOME")
    adb.shell(f"sleep {seconds}")
    pid_after = adb.shell(f"pidof {package}").text
    tunnels = parse_tunnels(adb.shell("ip addr").stdout)

    if not pid_after:
        return CheckResult(
            "LIF-01",
            f"Survives {seconds}s in background",
            FAIL,
            "le processus a ete tue pendant l'arriere-plan",
            [f"pid avant={pid_before or 'n/a'}", "pid apres=vide"],
        )

    adb.launch(package)
    adb.shell("sleep 2")
    focus = adb.focused_component()

    detail = f"pid {pid_before or '?'} -> {pid_after}"
    if not tunnels:
        return CheckResult(
            "LIF-01",
            f"Survives {seconds}s in background",
            FAIL,
            f"{detail}, mais le tunnel est tombe",
        )
    if package not in focus:
        return CheckResult(
            "LIF-01",
            f"Survives {seconds}s in background",
            FAIL,
            f"{detail}, tunnel intact, mais retour au premier plan rate ({focus or 'inconnu'})",
        )
    return CheckResult(
        "LIF-01",
        f"Survives {seconds}s in background",
        PASS,
        f"{detail}, tunnel intact, app revenue au premier plan",
    )


def check_rotation(adb: Adb, package: str) -> CheckResult:
    if package not in adb.focused_component():
        adb.launch(package)
        adb.shell("sleep 2")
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
    tunnels = parse_tunnels(adb.shell("ip addr").stdout)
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
