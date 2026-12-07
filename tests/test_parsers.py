from __future__ import annotations

from vpnqa.checks import (
    crash_lines,
    dns_servers,
    has_vpn_transport,
    parse_tunnels,
    route_device,
    service_components,
    vpn_dns_servers,
)

IP_LINK = """\
1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 qdisc noqueue state UNKNOWN
2: wlan0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc mq state UP
3: tun0: <POINTOPOINT,MULTICAST,NOARP,UP,LOWER_UP> mtu 1500 qdisc pfifo_fast state UP
"""


def test_parse_tunnels_finds_tun_and_ignores_physical_interfaces():
    assert parse_tunnels(IP_LINK) == ["tun0"]


def test_parse_tunnels_accepts_ppp_and_returns_nothing_when_absent():
    assert parse_tunnels("4: ppp0: <POINTOPOINT,UP> mtu 1400") == ["ppp0"]
    assert parse_tunnels("1: lo: <LOOPBACK>") == []


def test_route_device_reads_the_dev_field():
    assert route_device("8.8.8.8 dev tun0 table 1001 src 10.1.10.2 uid 0") == "tun0"
    assert route_device("local 8.8.8.8 dev lo src 8.8.8.8") == "lo"
    assert route_device("") is None


def test_has_vpn_transport():
    assert has_vpn_transport("NetworkAgentInfo{network{102}  ni{VPN CONNECTED extra: }")
    assert has_vpn_transport("nc{[ Transports: VPN Capabilities: INTERNET&NOT_VPN ]}")
    assert has_vpn_transport("NetworkAgentInfo{...} transports: TRANSPORT_VPN}")
    assert not has_vpn_transport("transports: TRANSPORT_WIFI}")


def test_has_vpn_transport_ignores_capability_negations():
    dump = (
        "NetworkAgentInfo{network{100}  ni{WIFI CONNECTED} "
        "nc{[ Transports: WIFI Capabilities: NOT_VPN&VALIDATED ]} "
        "Score(Policies : IS_VPN&EVER_VALIDATED) }"
    )
    assert not has_vpn_transport(dump)


def test_vpn_dns_servers_only_returns_the_vpn_agent_servers():
    dump = (
        "  NetworkAgentInfo{network{100}  ni{WIFI CONNECTED} "
        "lp{{InterfaceName: wlan0 DnsAddresses: [ /10.0.2.3 ] }} }\n"
        "  NetworkAgentInfo{network{102}  ni{VPN CONNECTED} "
        "lp{{InterfaceName: tun0 DnsAddresses: [ /10.42.0.1, /1.1.1.1 ] }} }\n"
    )
    assert vpn_dns_servers(dump) == ["10.42.0.1", "1.1.1.1"]
    assert vpn_dns_servers("NetworkAgentInfo{network{100}  ni{WIFI CONNECTED}}") == []


def test_dns_servers_are_deduplicated_and_stripped():
    dump = """
    DnsAddresses: [ /10.1.10.1, /10.1.10.1, /1.1.1.1 ]
    DnsAddresses: [ 8.8.8.8 ]
    """
    assert dns_servers(dump) == ["10.1.10.1", "1.1.1.1", "8.8.8.8"]


def test_crash_lines_keeps_only_failures():
    logcat = "\n".join(
        [
            "12-07 10:00:00.000 I/ActivityManager: Start proc",
            "12-07 10:00:01.000 E/AndroidRuntime: FATAL EXCEPTION: main",
            "12-07 10:00:02.000 W/ActivityManager: ANR in com.example.vpn",
            "12-07 10:00:03.000 I/chatty: uid=1000 idle",
        ]
    )
    found = crash_lines(logcat)
    assert len(found) == 2
    assert "FATAL EXCEPTION" in found[0]
    assert "ANR in" in found[1]


def test_service_components():
    dump = """
      * ServiceRecord{1a2b3c u0 com.example.vpn/.VpnService}
      * ServiceRecord{4d5e6f u0 com.example.vpn/.KeepAlive}
    """
    assert service_components(dump) == ["com.example.vpn/.VpnService", "com.example.vpn/.KeepAlive"]


