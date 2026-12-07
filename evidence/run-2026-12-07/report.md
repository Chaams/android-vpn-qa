# Campagne se.leap.riseupvpn

| Statut | ID | Verification | Detail |
| --- | --- | --- | --- |
| PASS | APP-01 | Application installed | se.leap.riseupvpn present |
| PASS | APP-02 | Cold start shows the app | focus: mCurrentFocus=Window{74bc09 u0 se.leap.riseupvpn/se.leap.bitmaskclient.base.MainActivity} |
| PASS | DEV-01 | Device reachable | sdk_gphone64_x86_64 / API 34 / x86_64 (emulateur) |
| PASS | LIF-01 | Survives 20s in background | pid 8209 -> 8209, tunnel intact, app revenue au premier plan |
| PASS | LIF-02 | Rotation does not kill the app | activite conservee en paysage |
| PASS | VPN-01 | Tunnel interface exists | interfaces: tun0 |
| PASS | VPN-02 | Default route uses the tunnel | 8.8.8.8 via tun0 |
| PASS | VPN-03 | DNS handled by the VPN | DNS du reseau VPN: 10.42.0.1 |
| PASS | VPN-04 | Force-stop tears the tunnel down | plus de tunnel, sortie par wlan0 |

**Total**: 9 — 9 PASS, 0 FAIL, 0 WARN, 0 SKIP
