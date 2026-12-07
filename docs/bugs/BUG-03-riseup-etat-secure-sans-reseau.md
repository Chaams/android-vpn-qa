# BUG-03 — Riseup VPN affiche « Connection Secure » alors qu'il n'y a plus de connectivité

| Champ | Valeur |
| --- | --- |
| Sévérité | **S3 — mineur** (état de sécurité affiché à tort, sans fuite) |
| Statut | Observé 1 fois, non reproduit faute de temps |
| Produit | Riseup VPN 1.7.1 (`versionCode` 188000, `targetSdk` 36), package `se.leap.riseupvpn` |
| APK | 78 896 436 octets, SHA-256 `a64b4612f99951b2930cdec8f06d076d8edcd0a295af0df9db95b0459fb8c74d` |
| Environnement | Émulateur Android 14 / API 34 `x86_64`, tunnel `tun0` établi |
| Découvert | 2026-12-07 entre 01:10:19 et 01:11:16 |

## Résumé

Mode avion activé pendant une connexion active. Pendant près d'une minute,
l'application continue d'afficher **« Secured Connection »** (puis
« Connection Secure ») et conserve l'interface `tun0` avec son adresse
`10.42.0.7/21`, alors qu'aucun paquet ne peut plus circuler. Un avertissement
« You have no working Internet connection » n'apparaît qu'après environ 57 s.
La reconnexion au retour du réseau est en revanche correcte.

## Préconditions

- Riseup VPN connecté, tunnel `tun0` présent, écran principal affiché.
- Réseau de l'émulateur actif (Wi-Fi NAT).

## Étapes de reproduction

1. Relever l'état : `adb shell ip addr` (tunnel présent) et capture de l'UI.
2. `adb shell cmd connectivity airplane-mode enable`
3. Attendre 10 s, relever `ip addr`, l'UI et `ping -c 1 -W 2 10.42.0.1`.
4. Attendre encore 45 s, relever de nouveau l'UI.
5. `adb shell cmd connectivity airplane-mode disable`, attendre 30 s, vérifier
   le trafic.

## Résultat attendu

Cf. TC-10 : un état « déconnecté » ou « en attente », sans revendiquer une
connexion sécurisée, puis une reconnexion automatique ou une action explicite.

## Résultat obtenu

- **+10 s** (01:10:19) : écran « Secured Connection », aucune mention de
  problème (`20-mode-avion-actif.png`). `tun0` toujours présent avec
  `10.42.0.7/21` ; `wlan0` et `eth0` sont `DOWN`.
- Ping vers la passerelle du tunnel : `1 packets transmitted, 0 received,
  100% packet loss`.
- **+57 s** (01:11:16) : le titre devient « Connection Secure » et un
  avertissement apparaît : « You have no working Internet connection. Once you
  get it back, you will be automatically connected to » (phrase tronquée),
  avec le bouton de déconnexion (`21-mode-avion-60s.png`).
- Retour du réseau (01:11:4x) : le trafic repasse par le tunnel sans action
  utilisateur ; l'IP publique redevient `51.159.197.229` à 01:15:57
  (`24-ip-sortie-vpn.txt`, via `tun1` `10.42.0.7`).

## Preuves

| Fichier | Moment | Contenu |
| --- | --- | --- |
| `20-mode-avion-actif.png` | 01:10:19 | « Secured Connection », aucun avertissement |
| `20-mode-avion-actif.xml` | 01:10:19 | textes UI : `Secured Connection`, `Paris` |
| `21-mode-avion-60s.png` | 01:11:16 | avertissement « no working Internet connection » |
| `22-retour-reseau-15s.png` | 01:11:42 | retour à « Secured Connection » |
| `23-retour-reseau.png` | 01:12:06 | idem, réseau revenu |
| `24-ip-sortie-vpn.txt` | 01:15:57 | IP publique via le tunnel : `51.159.197.229` |

Extraits `ip addr` pendant la coupure (journal de campagne) :

```text
16: wlan0: <BROADCAST,MULTICAST,UP> ... state DOWN
15: eth0:  <BROADCAST,MULTICAST>    ... state DOWN
20: tun0:  <POINTOPOINT,UP,LOWER_UP> ... state UNKNOWN
    inet 10.42.0.7/21 scope global tun0
```

## Analyse

- L'interface `tun0` est maintenue par le `VpnService` : c'est un comportement
  normal d'Android tant que le service tourne, même sans réseau sous-jacent.
- Le problème est le **libellé de statut** : « Secured Connection » suggère
  une protection active alors que l'appareil n'a plus aucune connectivité.
  L'avertissement ajouté à +57 s contredit le titre de l'écran.
- Il n'y a pas de fuite : sans réseau, il n'y a pas de trafic à faire fuir.
  Le risque est une mauvaise interprétation par l'utilisateur (ou par un
  outil qui se fierait à l'UI ou à la présence de `tun*`).
- La reconnexion automatique fonctionne, ce qui limite la gravité.

## Impact

- Indicateur de sécurité trompeur pendant une coupure réseau (jusqu'à ~1 min
  avant l'avertissement).
- Faux positifs possibles pour l'automatisation : un check qui ne regarde que
  l'existence de `tun*` conclut « connecté » alors qu'aucun paquet ne passe.
  C'est pourquoi les oracles de cette campagne combinent interface, route et
  IP publique de sortie.
- Aucune perte de données, aucun trafic hors tunnel : S3.

## Reproductibilité

1/1. La campagne n'a pas répété le scénario ; le résultat est donc à confirmer
sur un second passage avant d'être considéré comme systématique.

## Piste de correction (éditeur)

- Faire dépendre le libellé « Secure » de la validité du réseau sous-jacent
  (`ConnectivityManager` / `NetworkCapabilities`), pas seulement de l'état du
  `VpnService`.
- Afficher immédiatement « no Internet » ou « waiting for network » dès la
  perte de connectivité, et non après un délai d'une minute.
- Éviter le titre « Connection Secure » au-dessus d'un texte qui dit le
  contraire.
