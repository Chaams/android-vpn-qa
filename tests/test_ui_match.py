from __future__ import annotations

from vpnqa.checks import find_text_bounds

UI_XML = """<?xml version="1.0" encoding="UTF-8"?>
<hierarchy rotation="0">
  <node index="0" text="" resource-id="" class="android.widget.FrameLayout" bounds="[0,0][1080,2400]">
    <node index="1" text="Start" resource-id="com.example.vpn:id/connect" class="android.widget.Button" bounds="[240,1800][840,2000]" />
    <node index="2" text="" content-desc="Settings" class="android.widget.ImageButton" bounds="[960,80][1060,180]" />
  </node>
</hierarchy>
"""

PERMISSION_XML = """<?xml version="1.0" encoding="UTF-8"?>
<hierarchy rotation="0">
  <node text="Allow Psiphon to send you notifications?" class="android.widget.TextView" bounds="[133,1029][947,1162]" />
  <node text="Don’t allow" class="android.widget.Button" bounds="[133,1387][947,1534]" />
  <node text="Allow" class="android.widget.Button" bounds="[133,1240][947,1387]" />
</hierarchy>
"""


def test_find_text_bounds_returns_label_and_bounds():
    assert find_text_bounds(UI_XML, ["start"]) == ("Start", "[240,1800][840,2000]")


def test_find_text_bounds_is_case_insensitive_on_content_desc():
    assert find_text_bounds(UI_XML, ["SETTINGS"]) == ("Settings", "[960,80][1060,180]")


def test_find_text_bounds_returns_none_when_label_is_absent():
    assert find_text_bounds(UI_XML, ["stop", "deconnecter"]) is None


def test_exact_match_beats_a_title_that_contains_the_word():
    # Regression: tapping "allow" used to hit the dialog title.
    assert find_text_bounds(PERMISSION_XML, ["allow"]) == ("Allow", "[133,1240][947,1387]")
    assert find_text_bounds(PERMISSION_XML, ["don’t allow"]) == ("Don’t allow", "[133,1387][947,1534]")


def test_shortest_substring_wins_between_two_partial_matches():
    xml = """<hierarchy>
      <node content-desc="VPN connection" bounds="[53,2114][838,2271]" />
      <node content-desc="VPN connection settings" bounds="[870,2114][1028,2271]" />
    </hierarchy>"""
    assert find_text_bounds(xml, ["vpn connection"]) == ("VPN connection", "[53,2114][838,2271]")


def test_longer_label_still_matches_when_it_is_the_only_one():
    xml = """<hierarchy>
      <node content-desc="Disconnected, VPN connection" bounds="[53,2114][838,2271]" />
    </hierarchy>"""
    assert find_text_bounds(xml, ["vpn connection"]) == (
        "Disconnected, VPN connection",
        "[53,2114][838,2271]",
    )
