# android-vpn-qa

[![tests](https://github.com/Chaams/android-vpn-qa/actions/workflows/tests.yml/badge.svg)](https://github.com/Chaams/android-vpn-qa/actions/workflows/tests.yml)

Campagne de test d'une application VPN gratuite grand public sur Android,
pilotée par ADB, avec preuves brutes et rapport JUnit.

La cible était **Psiphon 2.5.13** (APK officiel `psiphon.ca`). Elle crashe en
`SIGILL` sur l'émulateur `x86_64` dès la première connexion
([BUG-01](docs/bugs/BUG-01-psiphon-sigill-emulateur-x86_64.md)) ; la campagne
a donc été rejouée sur **Riseup VPN 1.7.1**, application libre équivalente.
Les deux sont documentées, avec leurs échecs.

La question posée reste la même : **quand l'application dit « connecté »,
est-ce que le trafic passe réellement par le tunnel — et que se passe-t-il
quand on la met en arrière-plan, qu'on coupe le réseau ou qu'on la tue ?**

## Ce qu'il y a dans le dépôt

| Chemin | Contenu |
| --- | --- |
| [`TEST-PLAN.md`](TEST-PLAN.md) | Plan de test : périmètre, environnement, oracles, limites |
| [`docs/cas-de-test.md`](docs/cas-de-test.md) | 12 cas de test détaillés (préconditions, étapes, attendu) |
| [`docs/rapport-campagne.md`](docs/rapport-campagne.md) | Résultats réels de la campagne, y compris les échecs |
| [`docs/bugs/`](docs/bugs/) | 3 rapports de bug reproductibles |
| [`vpnqa/`](vpnqa/) | Harnais Python : `adb`, checks, rapport JUnit/Markdown |
| [`evidence/`](evidence/) | Snapshots horodatés : `ip addr`, routes, DNS, logcat, captures |
| [`scripts/`](scripts/) | Création de l'AVD et lancement de la campagne |

## Le harnais

Aucune dépendance externe, Python 3.10+.

```bash
python -m vpnqa doctor                                   # adb, appareil, app
python -m vpnqa record --label 03-tunnel-up --package se.leap.riseupvpn
python -m vpnqa run --package se.leap.riseupvpn \
  --connected --lifecycle --out evidence/run-2026-12-07
python -m vpnqa egress --out evidence/run-2026-12-07/24-ip-sortie-vpn.txt
```

`run` écrit `report.md`, `junit.xml` et `checks.json`. `record` capture, dans
un sous-dossier horodaté : `ip addr`, `ip route get 8.8.8.8`, `ip rule`,
`dumpsys connectivity`, `dumpsys activity services`, logcat, arbre UI et
capture d'écran. `egress` mesure l'IP publique de sortie avec `toybox nc`
(pas de `curl` sur les images émulateur), avec trois tentatives sur des hôtes
différents.

Les checks :

| ID | Vérification |
| --- | --- |
| `DEV-01` | appareil joignable, API, ABI, émulateur ou physique |
| `APP-01` | paquet installé + `versionName` |
| `APP-02` | démarrage à froid : app au premier plan, pas de crash |
| `VPN-01` | interface `tun*` présente |
| `VPN-02` | la route vers 8.8.8.8 sort par le tunnel, pas par `wlan0` |
| `VPN-03` | agent réseau VPN présent, DNS annoncés par ce réseau |
| `VPN-04` | `force-stop` démonte le tunnel (pas de tunnel zombie) |
| `LIF-01` | survit 20 s en arrière-plan, tunnel intact, retour au premier plan |
| `LIF-02` | rotation d'écran sans crash |

Les tests unitaires (36) tournent sans appareil : `python -m pytest`.

## Résultats

Campagne du 7 décembre 2026, émulateur Android 14 (API 34, `google_apis`,
`x86_64`). Détail complet : [`docs/rapport-campagne.md`](docs/rapport-campagne.md).

- **9 / 9 checks automatisés PASS** sur Riseup VPN (`exit=0`).
- **Tunnel** : `tun0` en 3 s, route `8.8.8.8 dev tun0`, DNS `10.42.0.1`.
- **Sortie** : IP publique `102.104.230.54` hors VPN → `51.159.197.229` via
  le tunnel ; retour à l'IP directe après déconnexion.
- **Cycle de vie** : arrière-plan 20 s et rotation sans perte du tunnel,
  `force-stop` démonte proprement, déconnexion volontaire en 2 s.
- **Mode avion / retour réseau** : le tunnel survit à la coupure, le trafic
  reprend seul au retour — mais l'UI affiche « Secured Connection » pendant
  la coupure ([BUG-03](docs/bugs/BUG-03-riseup-etat-secure-sans-reseau.md)).
- **Psiphon** : bloqué avant tout test de tunnel par un crash natif
  ([BUG-01](docs/bugs/BUG-01-psiphon-sigill-emulateur-x86_64.md)) ; un
  second bug d'UI a été reproduit
  ([BUG-02](docs/bugs/BUG-02-psiphon-dialogue-notifications.md)).

Aucun bug S1 (fuite de trafic) n'a été observé : quand le tunnel est annoncé
et fonctionnel, route, DNS et IP publique passent par lui.

## Limites

Elles sont détaillées dans le plan de test (§6) et dans le rapport (§9) ; les
principales :

- campagne sur **émulateur** (API 34, image `google_apis`), pas sur téléphone
  réel : ni Doze, ni tueurs de tâches constructeurs, ni vraie radio ;
- bascule Wi-Fi ↔ cellulaire **simulée** (`svc wifi disable`) ; l'émulateur
  remonte `eth0` en secours, donc le cas TC-11 teste un changement
  d'interface, pas un handover 4G ;
- **pas d'interception TLS** : l'analyse s'arrête à la couche réseau
  observable (interfaces, routes, DNS, logcat) ;
- **un seul Android** (API 34) et, après le crash de Psiphon, **une seule
  application réellement testée** de bout en bout (Riseup 1.7.1).

## Licence

MIT — voir [`LICENSE`](LICENSE).
