# Rapport de campagne — VPN gratuit sur Android

Campagne menée le **7 décembre 2026** sur un émulateur Android 14 (API 34),
avec collecte de preuves par ADB. Toutes les affirmations ci-dessous renvoient
à un fichier de `evidence/run-2026-12-07/` ; rien n'est reconstitué de mémoire.

## 1. Résumé

La cible prévue était **Psiphon 2.5.13** (APK officiel `psiphon.ca`). Elle n'a
pas pu être testée au-delà du consentement VPN : à la première tentative de
connexion, son processus natif meurt en `SIGILL`, puis l'application crashe à
chaque lancement jusqu'à un `pm clear`. C'est le **BUG-01**, reproduit quatre
fois, avec huit tombstones conservés.

La campagne a donc été rejouée sur **Riseup VPN 1.7.1**, application libre
comparable (pas de compte, un seul bouton, binaire `x86_64`), pour exécuter
les 12 cas prévus. Les résultats ci-dessous portent sur Riseup, sauf mention
contraire.

| Indicateur | Valeur |
| --- | --- |
| Checks automatisés | **9 / 9 PASS** (`report.md`, `junit.xml`) |
| Cas de test exécutés | 12, dont 1 échec partiel (TC-10) et 1 PASS partiel (TC-11) |
| Bugs retenus | 3 : 1 × S2, 2 × S3 |
| Fuite de trafic observée tunnel établi | aucune sur les oracles testés |
| IP publique de sortie | directe `102.104.230.54` → tunnel `51.159.197.229` |
| DNS pendant la connexion | `10.42.0.1`, annoncé par le réseau VPN |

## 2. Environnement

| Élément | Valeur |
| --- | --- |
| Hôte | Windows 11, ADB 37.0.3 |
| Émulateur | AVD `vpnqa-api34`, image `google_apis` `x86_64` |
| Android | 14, build `UE1A.230829.050`, API 34, `userdebug` |
| Appareil vu par ADB | `sdk_gphone64_x86_64`, écran 1080 × 2400 |
| Réseau | NAT émulateur : `wlan0` `10.0.2.16/24`, passerelle `10.0.2.2`, DNS `10.0.2.3`, SSID `AndroidWifi` |
| Harnais | `vpnqa` (ce dépôt), Python 3.12, sans dépendance externe |

### Applications

| Application | Version | Package | APK | ABI embarquées |
| --- | --- | --- | --- | --- |
| Psiphon | 2.5.13 (`versionCode` 509, `targetSdk` 36) | `com.psiphon3` | 41 704 953 octets<br>`e135e859884b8438512c2f4401c0e8f146bb9e9facebdea1df3b74aad9906657` | `arm64-v8a`, `armeabi-v7a` |
| Riseup VPN | 1.7.1 (`versionCode` 188000, `targetSdk` 36) | `se.leap.riseupvpn` | 78 896 436 octets<br>`a64b4612f99951b2930cdec8f06d076d8edcd0a295af0df9db95b0459fb8c74d` | `arm64-v8a`, `armeabi-v7a`, `x86`, `x86_64` |

Les deux APK ont été téléchargés depuis les sites officiels des éditeurs
(`psiphon.ca`, `riseup.net`) ; aucune redistribution dans ce dépôt.

## 3. Déroulé

| Heure | Étape | Preuve |
| --- | --- | --- |
| 00:58 | Lancement de Psiphon, onboarding | `02-app-lancee.png`, `03-*.png` |
| 01:00 | Refus de la permission notifications | `03d-notifications-refusees.png` |
| 01:01 | Dialogue « Notification Permission Needed » au moment de connecter | `05-dialogue-systeme-vpn.png` |
| 01:02 | Consentement VPN accordé, puis crash `SIGILL` | `tombstones/`, `32-*`, `09-etat-connexion.png` |
| 01:04 | Installation et onboarding de Riseup VPN | `10-*`, `10b-*`, `11-*` |
| 01:06 | Tunnel établi (`tun0`, `10.42.0.30/21`) | `14-riseup-connecte.png`, `15-tunnel-etabli/` |
| 01:07 | Premier `vpnqa run` : 2 faux négatifs du harnais, corrigés | `00-logcat-brut.txt` |
| 01:09 | Second `vpnqa run` : 9/9 PASS | `report.md`, `junit.xml` |
| 01:10–01:11 | Mode avion, observation de l'état UI | `20-*.png`, `21-*.png`, `25-etat-incertain.png` |
| 01:12 | Retour du réseau, sortie VPN retrouvée | `22-*`, `23-*`, `24-ip-sortie-vpn.txt` |
| 01:16 | Déconnexion volontaire, tunnel démonté en 2 s | `25-*`, `26-deconnecte/`, `27-ip-sortie-directe.txt` |
| 01:17 | Coupure Wi-Fi, tunnel maintenu | `28-wifi-off-20s.png`, `29-ip-sortie-wifi-off.txt` |
| 01:18 | Nouvelle tentative Psiphon : crash immédiat | `31-psiphon-crash.png` |
| 01:21–01:22 | Relances de Psiphon : crash à chaque fois | `tombstones/tombstone_04..07.txt` |
| 01:23–01:25 | Reproduction contrôlée du BUG-02 après `pm clear` | `37-*` à `44-*` |

## 4. Checks automatisés

Commande :

```powershell
$env:ANDROID_SDK_ROOT = "E:\Android\Sdk"
python -m vpnqa run --package se.leap.riseupvpn --connected --lifecycle `
  --out evidence/run-2026-12-07
```

Résultat : `exit=0`, **9 PASS, 0 FAIL, 0 WARN, 0 SKIP** (`report.md`).

| ID | Vérification | Détail mesuré |
| --- | --- | --- |
| `DEV-01` | Appareil joignable | `sdk_gphone64_x86_64` / API 34 / `x86_64` (émulateur) |
| `APP-01` | Application installée | `se.leap.riseupvpn` |
| `APP-02` | Démarrage à froid | `MainActivity` au premier plan |
| `VPN-01` | Interface tunnel | `tun0` |
| `VPN-02` | Route par défaut | `8.8.8.8` via `tun0` |
| `VPN-03` | DNS du réseau VPN | `10.42.0.1` annoncé par l'agent VPN |
| `LIF-01` | Arrière-plan 20 s | PID `8209` → `8209`, tunnel intact, app revenue au premier plan |
| `LIF-02` | Rotation | activité conservée en paysage |
| `VPN-04` | Arrêt forcé | plus de tunnel, sortie par `wlan0` |

Le détail machine est aussi dans `checks.json` et `junit.xml`.

## 5. Cas de test

Les 12 cas et leurs étapes sont dans [`cas-de-test.md`](cas-de-test.md).

| Cas | Résultat | Preuve / commentaire |
| --- | --- | --- |
| TC-01 installation et démarrage | **PASS** | Psiphon s'installe et démarre ; Riseup aussi (`10-riseup-accueil.png`) |
| TC-02 consentement `VpnService` | **PASS** (Riseup) | dialogue « Connection request » affiché une fois (`11-riseup-demande-vpn.png`). Sur Psiphon, le dialogue est accordé mais la connexion crashe ensuite (BUG-01) |
| TC-03 établissement du tunnel | **PASS** | `tun0` présent 3 s après l'appui (`15-tunnel-etabli/ip-addr.txt`) |
| TC-04 tout le trafic par le tunnel | **PASS** | `8.8.8.8 dev tun0 table 1018 src 10.42.0.30` |
| TC-05 DNS par le tunnel | **PASS** | agent VPN `network{102}` : `DnsAddresses: [ /10.42.0.1 ]` |
| TC-06 déconnexion volontaire | **PASS** | confirmation « Cancel connection? », puis plus de `tun*` en 2 s ; sortie directe retrouvée (`26-*`, `27-*`) |
| TC-07 arrière-plan 20 s | **PASS** | `LIF-01`, PID inchangé, tunnel intact |
| TC-08 rotation | **PASS** | `LIF-02` après correction du harnais |
| TC-09 arrêt forcé | **PASS** | `VPN-04`, tunnel démonté, réseau utilisable |
| TC-10 mode avion | **ÉCHEC partiel (S3)** | l'app affiche « Secured Connection » alors qu'il n'y a plus de réseau ; voir BUG-03. Reconnexion automatique correcte au retour |
| TC-11 bascule Wi-Fi → cellulaire | **PASS partiel** | `svc wifi disable` : le tunnel reste établi et l'IP de sortie reste `51.159.197.229` (`29-ip-sortie-wifi-off.txt`) ; interfaces et route dans `28b-wifi-off/`. L'émulateur a remonté `eth0`, donc c'est une bascule Wi-Fi → Ethernet virtuel, pas un handover 4G |
| TC-12 reconnexion après retour réseau | **PASS** | au retour du réseau, le trafic repasse par le tunnel sans action ; IP VPN `51.159.197.229` à 01:15:57 (`24-ip-sortie-vpn.txt`) |

## 6. Preuves réseau

### Avant connexion

```text
$ adb shell ip route get 8.8.8.8
8.8.8.8 via 10.0.2.2 dev wlan0 src 10.0.2.16
$ adb shell ip addr            # aucun tun*
```

IP publique vue par un service HTTP : `102.104.230.54`
(`27-ip-sortie-directe.txt`).

### Tunnel établi

```text
$ adb shell ip addr
15: tun0: <POINTOPOINT,UP,LOWER_UP> ... mtu 1500
    inet 10.42.0.30/21 scope global tun0

$ adb shell ip route get 8.8.8.8
8.8.8.8 dev tun0 table 1018 src 10.42.0.30

$ dumpsys connectivity   # agent réseau VPN
NetworkAgentInfo{network{102} ni{VPN CONNECTED}
  lp{{InterfaceName: tun0 ... DnsAddresses: [ /10.42.0.1 ] ...}}
```

IP publique vue à travers le tunnel : `51.159.197.229`
(`24-ip-sortie-vpn.txt`), soit une adresse différente de celle de l'hôte,
cohérente avec le nœud de sortie « Paris » affiché par l'application. Ce
relevé appartient à une session ultérieure (interface `tun1`, adresse
`10.42.0.7`), d'où la différence de numéro avec l'extrait `ip addr`
ci-dessus.

### Mesure de l'IP de sortie

`curl` est absent des images émulateur ; la requête HTTP/1.0 est envoyée avec
`toybox nc`, le fichier de requête étant poussé sur l'appareil pour éviter
toute corruption des CRLF par le shell. Les services publics renvoient parfois
un corps vide : trois tentatives sur des hôtes différents
(`ifconfig.me`, `checkip.amazonaws.com`, `api.ipify.org`) sont faites avant
d'abandonner. Commande : `python -m vpnqa egress --out <fichier>`.

### Après déconnexion

Plus de `tun*`, route `1.1.1.1 via 10.0.2.2 dev wlan0`, IP publique de
nouveau `102.104.230.54`.

## 7. Bugs

| ID | Sévérité | Titre | Fichier |
| --- | --- | --- | --- |
| BUG-01 | S2 | Psiphon 2.5.13 crashe en `SIGILL` sur émulateur `x86_64`, puis ne se relance plus | [`bugs/BUG-01-psiphon-sigill-emulateur-x86_64.md`](bugs/BUG-01-psiphon-sigill-emulateur-x86_64.md) |
| BUG-02 | S3 | Psiphon affiche « Notification Permission Needed » alors que la connexion démarre, et connecte même après un second refus | [`bugs/BUG-02-psiphon-dialogue-notifications.md`](bugs/BUG-02-psiphon-dialogue-notifications.md) |
| BUG-03 | S3 | Riseup VPN affiche « Connection Secure » sans connectivité, tunnel conservé | [`bugs/BUG-03-riseup-etat-secure-sans-reseau.md`](bugs/BUG-03-riseup-etat-secure-sans-reseau.md) |

Aucun bug S1 (fuite) n'a été observé : quand le tunnel est annoncé et
fonctionnel, la route et le DNS passent par lui, et l'IP publique change.
Quand il ne l'est plus (mode avion), il n'y a simplement plus de trafic.

## 8. Ce qui n'a pas fonctionné, et pourquoi

1. **Psiphon sur l'émulateur.** L'APK ne contient que des bibliothèques
   `arm64-v8a`/`armeabi-v7a` ; l'image `x86_64` les exécute via traduction
   ARM. Le runtime Go (`libgojni.so`, thread `DefaultDispatch`) meurt en
   `SIGILL`. Après le premier crash, chaque lancement crashe aussi ;
   `pm clear` restaure un démarrage normal. Voir BUG-01.
2. **`sdkmanager` / `android sdk install`.** Bloqués indéfiniment, zéro octet
   téléchargé, probablement faute de TTY. Contournement : téléchargement
   direct de l'image système et vérification du SHA-1.
3. **Bascule Wi-Fi → 4G.** L'émulateur n'a pas de modem. `svc wifi disable`
   coupe bien `wlan0`, mais Android remonte `eth0` (`10.0.2.15`), qui sert
   alors d'uplink au tunnel. Le cas TC-11 prouve donc la continuité du tunnel
   lors d'un changement d'interface, pas un handover cellulaire réel.
4. **Interception TLS.** Abandonnée : Proxyman est macOS uniquement, Charles
   est payant, et un VPN capture le trafic sous la couche proxy. L'analyse
   reste au niveau observable (interfaces, routes, DNS, logcat).
5. **Faux négatif `VPN-03`.** Le premier `vpnqa run` a renvoyé FAIL parce que
   le parseur cherchait `TRANSPORT_VPN`, absent du format `ni{VPN CONNECTED}`
   d'API 34. Parseur corrigé, test dédié ajouté.
6. **Faux négatif `LIF-02`.** Le check de rotation regardait l'activité au
   premier plan alors que le lanceur était affiché après la rotation. Le check
   relance désormais l'application et vérifie qu'elle revient au premier plan.
7. **Mesure d'IP instable.** `checkip.amazonaws.com` et `icanhazip.com`
   renvoient parfois un corps vide depuis l'émulateur ; d'où les tentatives
   multiples décrites en §6.
8. **Deux VPN actifs.** Android n'autorise qu'un `VpnService` à la fois :
   lancer Psiphon a remplacé le tunnel Riseup, qui est passé à
   « Unsecured Connection ». C'est une limite de la plateforme, pas un bug
   applicatif ; cela a été observé à 01:25 (`44-psiphon-apres-second-refus.png`).

## 9. Limites

- Campagne sur **émulateur**, pas sur téléphone réel : ni Doze, ni tueurs de
  tâches constructeurs, ni radio cellulaire.
- **Une seule version d'Android** (14 / API 34) et, après le BUG-01, **une
  seule application réellement testée** (Riseup 1.7.1).
- **Pas d'interception TLS** ni d'analyse du chiffrement, des serveurs ou de
  la politique de logs des éditeurs.
- **Pas de test de débit** ni de qualité de streaming.
- Les mesures d'IP publique dépendent de services tiers et de l'heure ; elles
  prouvent un changement de chemin, pas une localisation géographique.
- La coupure Wi-Fi est simulée et l'émulateur fournit un uplink `eth0` de
  secours (voir §8.3).

## 10. Reproduire

```powershell
$env:ANDROID_SDK_ROOT = "E:\Android\Sdk"

# 1. émulateur
E:\Android\Sdk\emulator\emulator.exe -avd vpnqa-api34 -no-snapshot -no-boot-anim

# 2. application
adb install -r E:\Android\apks\riseupvpn.apk

# 3. campagne automatisée (tunnel déjà établi à la main)
python -m vpnqa run --package se.leap.riseupvpn --connected --lifecycle `
  --out evidence/run-2026-12-07

# 4. preuve d'IP de sortie
python -m vpnqa egress --out evidence/run-2026-12-07/24-ip-sortie-vpn.txt

# 5. tests unitaires du harnais
python -m pytest
```

## 11. Organisation des preuves

| Chemin | Contenu |
| --- | --- |
| `01-avant-connexion/` | snapshot complet sans tunnel |
| `15-tunnel-etabli/`, `25-*`, `26-deconnecte/`, `28b-*`, `30b-*` | snapshots horodatés (interfaces, routes, règles, DNS, logcat, UI, écran) |
| `20-*` à `23-*` | mode avion et retour réseau |
| `24-*`, `27-*`, `29-*` | IP publique de sortie via VPN / directe / Wi-Fi coupé |
| `tombstones/tombstone_00..07.txt` | traces natives Psiphon |
| `32-*`, `33-*` | logcat du crash Psiphon et extrait filtré |
| `report.md`, `junit.xml`, `checks.json` | résultat machine des 9 checks |

Les captures d'écran et arbres UI (`*.png`, `*.xml`) sont à la racine de
`evidence/run-2026-12-07/`, nommés selon l'étape du scénario.
