from __future__ import annotations

from conftest import IP_LINK_NO_TUN, IP_LINK_TUN, FakeAdb

from vpnqa.checks import (
    FAIL,
    PASS,
    WARN,
    check_app_installed,
    check_device,
    check_dns,
    check_force_stop_teardown,
    check_routing,
    check_survives_background,
    check_tunnel,
)


def test_check_device_reports_an_emulator():
    adb = FakeAdb(
        {
            "getprop ro.product.model": (0, "sdk_gphone64_x86_64"),
            "getprop ro.build.version.sdk": (0, "34"),
            "getprop ro.product.cpu.abi": (0, "x86_64"),
            "getprop ro.kernel.qemu": (0, "1"),
        }
    )
    result = check_device(adb)
    assert result.status == PASS
    assert "emulateur" in result.detail
    assert "API 34" in result.detail


def test_check_device_fails_when_props_are_empty():
    adb = FakeAdb({"getprop": (0, "")})
    assert check_device(adb).status == FAIL


def test_check_app_installed_detects_presence_and_absence():
    present = FakeAdb(
        {
            "pm list packages com.example": (0, "package:com.example.vpn\n"),
            "dumpsys package": (0, "versionName=1.2.3"),
        }
    )
    result = check_app_installed(present, "com.example.vpn")
    assert result.status == PASS
    assert result.evidence == ["versionName=1.2.3"]

    absent = FakeAdb({"pm list packages": (0, "package:com.other.app\n")})
    assert check_app_installed(absent, "com.example.vpn").status == FAIL


def test_check_tunnel_passes_with_tun0():
    adb = FakeAdb({"ip addr": (0, IP_LINK_TUN)})
    assert check_tunnel(adb).status == PASS


def test_check_routing_fails_when_traffic_bypasses_the_tunnel():
    adb = FakeAdb(
        {
            "ip addr": (0, IP_LINK_TUN),
            "ip route get 8.8.8.8": (0, "8.8.8.8 dev wlan0 table 1011 src 192.168.1.7"),
        }
    )
    result = check_routing(adb)
    assert result.status == FAIL
    assert "wlan0" in result.detail
    assert "tun0" in result.detail


def test_check_routing_passes_when_the_route_goes_through_the_tunnel():
    adb = FakeAdb(
        {
            "ip addr": (0, IP_LINK_TUN),
            "ip route get 8.8.8.8": (0, "8.8.8.8 dev tun0 table 1001 src 10.1.10.2"),
        }
    )
    assert check_routing(adb).status == PASS


def test_check_dns_passes_with_the_api34_vpn_agent_format():
    dump = (
        "NetworkAgentInfo{network{100}  ni{WIFI CONNECTED} "
        "lp{{InterfaceName: wlan0 DnsAddresses: [ /10.0.2.3 ] }} }\n"
        "NetworkAgentInfo{network{102}  ni{VPN CONNECTED} "
        "lp{{InterfaceName: tun0 DnsAddresses: [ /10.42.0.1 ] }} }\n"
    )
    adb = FakeAdb({"dumpsys connectivity": (0, dump)})
    result = check_dns(adb)
    assert result.status == PASS
    assert "10.42.0.1" in result.detail
    assert "10.0.2.3" not in result.detail


def test_check_dns_warns_when_the_vpn_advertises_no_server():
    adb = FakeAdb({"dumpsys connectivity": (0, "NetworkAgentInfo{network{102}  ni{VPN CONNECTED} }")})
    assert check_dns(adb).status == WARN


def test_check_dns_fails_without_a_vpn_network():
    adb = FakeAdb({"dumpsys connectivity": (0, "transports: TRANSPORT_WIFI}\nDnsAddresses: [ 8.8.8.8 ]")})
    assert check_dns(adb).status == FAIL


def test_background_check_fails_when_the_process_is_killed():
    adb = FakeAdb(
        {
            "pidof com.example.vpn": (1, ""),
            "ip addr": (0, IP_LINK_TUN),
        }
    )
    result = check_survives_background(adb, "com.example.vpn", seconds=1)
    assert result.status == FAIL
    assert "tue" in result.detail


def test_background_check_fails_when_the_tunnel_drops():
    adb = FakeAdb(
        {
            "pidof com.example.vpn": (0, "4321"),
            "ip addr": (0, IP_LINK_NO_TUN),
        }
    )
    result = check_survives_background(adb, "com.example.vpn", seconds=1)
    assert result.status == FAIL
    assert "tunnel est tombe" in result.detail


def test_background_check_passes_and_confirms_the_app_came_back():
    adb = FakeAdb(
        {
            "pidof com.example.vpn": (0, "4321"),
            "ip addr": (0, IP_LINK_TUN),
            "dumpsys activity": (0, "mResumedActivity: ActivityRecord{1 u0 com.example.vpn/.Main t1}"),
        }
    )
    result = check_survives_background(adb, "com.example.vpn", seconds=1)
    assert result.status == PASS
    assert "premier plan" in result.detail


def test_force_stop_check_flags_a_tunnel_left_behind():
    adb = FakeAdb(
        {
            "ip addr": (0, IP_LINK_TUN),
            "ip route get 8.8.8.8": (0, "8.8.8.8 dev tun0"),
        }
    )
    result = check_force_stop_teardown(adb, "com.example.vpn")
    assert result.status == FAIL
    assert "tun0" in result.detail
