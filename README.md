# android-vpn-qa

[![tests](https://github.com/Chaams/android-vpn-qa/actions/workflows/tests.yml/badge.svg)](https://github.com/Chaams/android-vpn-qa/actions/workflows/tests.yml)

Campagne de test d'une application VPN gratuite grand public sur Android
(Psiphon, APK officiel), avec un harnais piloté par ADB qui produit des
preuves brutes et un rapport JUnit.

L'objectif n'est pas de noter Psiphon, mais de répondre à une question
vérifiable depuis l'appareil : **quand l'application dit « connecté », est-ce
que le trafic passe réellement par le tunnel — et que se passe-t-il quand on
la met en arrière-plan, qu'on coupe le réseau ou qu'on la tue ?**

## Ce qu'il y a dans le dépôt

| Chemin | Contenu |
| --- | --- |
| [`TEST-PLAN.md`](TEST-PLAN.md) | Plan de test : périmètre, environnement, oracles, limites |
| [`docs/cas-de-test.md`](docs/cas-de-test.md) | 12 cas de test détaillés (préconditions, étapes, attendu) |
| [`docs/rapport-campagne.md`](docs/rapport-campagne.md) | Résultats réels de la campagne, y compris les échecs |
| [`docs/bugs/`](docs/bugs/) | Rapports de bug reproductibles |
| [`vpnqa/`](vpnqa/) | Harnais Python : `adb`, checks, rapport JUnit/Markdown |
| [`evidence/`](evidence/) | Snapshots horodatés : `ip link`, routes, DNS, logcat, captures |
| [`scripts/`](scripts/) | Création de l'AVD et lancement de la campagne |

## Le harnais

Aucune dépendance externe, Python 3.10+.

```bash
python -m vpnqa doctor                                   # adb, appareil, app
python -m vpnqa record --label 03-tunnel-up --package com.psiphon3
python -m vpnqa run --package com.psiphon3 \
  --apk apks/psiphon.apk --connect --lifecycle --out evidence/run-2026-12-07
```

`run` écrit `report.md`, `junit.xml` et `checks.json`. Les checks :

| ID | Vérification |
| --- | --- |
| `DEV-01` | appareil joignable, API, ABI, émulateur ou physique |
| `APP-01` | paquet installé + `versionName` |
| `APP-02` | démarrage à froid : app au premier plan, pas de crash |
| `VPN-01` | interface `tun*` présente |
| `VPN-02` | la route vers 8.8.8.8 sort par le tunnel, pas par `wlan0` |
| `VPN-03` | réseau `TRANSPORT_VPN` actif et DNS annoncés |
| `VPN-04` | `force-stop` démonte le tunnel (pas de tunnel zombie) |
| `LIF-01` | survit 20 s en arrière-plan, tunnel intact |
| `LIF-02` | rotation d'écran sans crash |

Les tests unitaires (25) tournent sans appareil : `python -m pytest`.

## Résultats

À compléter après la campagne — voir [`docs/rapport-campagne.md`](docs/rapport-campagne.md).

## Limites

Elles sont détaillées dans le plan de test (§6) ; les principales :

- campagne sur **émulateur** (API 34, image `google_apis`), pas sur téléphone
  réel : ni Doze, ni tueurs de tâches constructeurs, ni vraie radio ;
- bascule Wi-Fi ↔ cellulaire **simulée** (`svc wifi disable`) ;
- **pas d'interception TLS** : Psiphon protège son propre trafic, l'analyse
  s'arrête à la couche réseau observable ;
- une seule version d'Android, un seul éditeur, une seule app.

## Licence

MIT — voir [`LICENSE`](LICENSE).
