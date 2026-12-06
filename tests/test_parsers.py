from __future__ import annotations

from vpnqa.checks import (
    crash_lines,
    dns_servers,
    find_text_bounds,
    has_vpn_transport,
    parse_tunnels,
    route_device,
    service_components,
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
    assert has_vpn_transport("NetworkAgentInfo{...} transports: TRANSPORT_VPN}")
    assert not has_vpn_transport("transports: TRANSPORT_WIFI}")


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


UI_XML = """<?xml version="1.0" encoding="UTF-8"?>
<hierarchy rotation="0">
  <node index="0" text="" resource-id="" class="android.widget.FrameLayout" bounds="[0,0][1080,2400]">
    <node index="1" text="Start" resource-id="com.example.vpn:id/connect" class="android.widget.Button" bounds="[240,1800][840,2000]" />
    <node index="2" text="" content-desc="Settings" class="android.widget.ImageButton" bounds="[960,80][1060,180]" />
  </node>
</hierarchy>
"""


def test_find_text_bounds_returns_label_and_bounds():
    assert find_text_bounds(UI_XML, ["start"]) == ("Start", "[240,1800][840,2000]")


def test_find_text_bounds_is_case_insensitive_on_content_desc():
    assert find_text_bounds(UI_XML, ["SETTINGS"]) == ("Settings", "[960,80][1060,180]")


def test_find_text_bounds_returns_none_when_label_is_absent():
    assert find_text_bounds(UI_XML, ["stop", "deconnecter"]) is None
