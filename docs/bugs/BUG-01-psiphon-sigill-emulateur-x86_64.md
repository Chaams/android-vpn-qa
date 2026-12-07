# BUG-01 — Psiphon 2.5.13 crashe en `SIGILL` sur émulateur `x86_64`, puis ne se relance plus

| Champ | Valeur |
| --- | --- |
| Sévérité | **S2 — majeur** |
| Statut | Reproduit (4 sessions de crash, 8 tombstones conservés) |
| Produit | Psiphon 2.5.13 (`versionCode` 509, `targetSdk` 36), package `com.psiphon3` |
| APK | 41 704 953 octets, SHA-256 `e135e859884b8438512c2f4401c0e8f146bb9e9facebdea1df3b74aad9906657`, source `psiphon.ca` |
| Environnement | Émulateur Android 14 / API 34, image `google_apis` `x86_64`, AVD `vpnqa-api34`, ADB 37.0.3 |
| Découvert | 2026-12-07 à 01:02 (première connexion) |

## Résumé

À la première tentative de connexion, le processus `com.psiphon3:vpn` meurt
avec `signal 4 (SIGILL)`, sur le thread `DefaultDispatch` du runtime Go
(`libgojni.so`). Après ce crash, **chaque lancement de l'application crashe
aussi**, cette fois dans le processus principal, jusqu'à un `pm clear` (ou une
réinstallation). L'application est donc inutilisable après la première
tentative de connexion sur cet émulateur.

## Préconditions

- Émulateur `x86_64` (API 34), application installée, onboarding terminé.
- Permission notifications accordée, consentement `VpnService` accordé.

## Étapes de reproduction

1. Installer l'APK officiel et terminer l'onboarding.
2. Accorder la permission notifications, puis accepter le dialogue
   « Connection request ».
3. Attendre l'établissement du tunnel.
4. Relancer l'application après le crash.

## Résultat attendu

Le tunnel s'établit, ou l'application affiche une erreur explicite et reste
utilisable.

## Résultat obtenu

- Étape 3 : le processus VPN meurt en `SIGILL` ; l'UI revient à l'écran
  « Disconnected » sans message d'erreur
  (`09-etat-connexion.png`, à 01:03:48).
- Étape 4 : le processus principal meurt à son tour au démarrage ; un dialogue
  système « Application Error » apparaît, puis l'application ne s'ouvre plus.
- `pm clear com.psiphon3` restaure un démarrage normal (vérifié : capture
  `36-psiphon-apres-pm-clear.png`, écran « Start »).

## Preuves

### Tombstones

Huit tombstones ont été récupérés dans
`evidence/run-2026-12-07/tombstones/` :

| Fichier | Horodatage | Processus | Signal |
| --- | --- | --- | --- |
| `tombstone_00.txt` | 01:02:42 | `com.psiphon3:vpn` | `SIGILL` |
| `tombstone_01.txt` | 01:02:43 | `com.psiphon3:vpn` | `SIGILL` |
| `tombstone_02.txt` | 01:17:58 | `com.psiphon3:vpn` | `SIGILL` |
| `tombstone_03.txt` | 01:17:58 | `com.psiphon3` (principal) | `SIGILL` |
| `tombstone_04.txt` | 01:21:50 | `com.psiphon3` (principal) | `SIGILL` |
| `tombstone_05.txt` | 01:21:51 | `com.psiphon3:vpn` | `SIGILL` |
| `tombstone_06.txt` | 01:22:02 | `com.psiphon3` (principal) | `SIGILL` |
| `tombstone_07.txt` | 01:22:02 | `com.psiphon3:vpn` | `SIGILL` |

Extrait de `tombstone_00.txt` (première connexion) :

```text
Cmdline: com.psiphon3:vpn
pid: 6266, tid: 7183, name: DefaultDispatch  >>> com.psiphon3:vpn <<<
uid: 10192
signal 4 (SIGILL), code -6 (SI_TKILL), fault addr --------
...
#00 pc 00000000000b7f77  /apex/com.android.runtime/lib64/bionic/libc.so (tgkill+7)
#01 pc 00000000003acbf9  <anonymous:703377632000>
```

Extrait de `tombstone_04.txt` (relance de l'application, processus principal,
2 s après le démarrage) :

```text
Process uptime: 2s
Cmdline: com.psiphon3
pid: 11015, tid: 11058, name: DefaultDispatch  >>> com.psiphon3 <<<
signal 4 (SIGILL), code -6 (SI_TKILL), fault addr --------
```

### Logcat

`evidence/run-2026-12-07/32-logcat-crash-psiphon.txt` (953 Ko) et
`33-extrait-crash-psiphon.txt` :

```text
F/libc    ( 6216): Fatal signal 4 (SIGILL), code -6 (SI_TKILL) in tid 10482 (DefaultDispatch), pid 6216 (com.psiphon3)
F/libc    (10463): Fatal signal 4 (SIGILL), code -6 (SI_TKILL) in tid 10507 (DefaultDispatch), pid 10463 (om.psiphon3:vpn)
W/om.psiphon3:vpn(10463): Unexpected CPU variant for x86: x86_64.
W/om.psiphon3:vpn(10463): Known variants: atom, sandybridge, silvermont, goldmont, goldmont-plus, tremont, kabylake, default
I/ActivityManager(  541): Scheduling restart of crashed service com.psiphon3/ca.psiphon.library.PsiphonVpnService in 1000ms
```

La reproduction contrôlée du 01:25 (`45-logcat-second-refus.txt`) montre le
même enchaînement : démarrage du service VPN, puis `SIGILL` 1 s plus tard,
puis redémarrage planifié.

### Composition de l'APK

Inspection de l'archive (aucune bibliothèque `x86_64`/`x86`) :

```text
ABI: ['arm64-v8a', 'armeabi-v7a']
  lib/arm64-v8a/libgojni.so  29.8 MB
  lib/arm64-v8a/libtun2socks.so 0.2 MB
  lib/arm64-v8a/libflutter.so 10.8 MB
```

## Analyse

Ce qui est établi par les preuves :

- le crash est natif et systématique (`SIGILL`, pas d'exception Java) ;
- il touche le thread `DefaultDispatch`, commun aux processus principal et VPN,
  donc le runtime Go embarqué (`libgojni.so`), et non l'UI Flutter ;
- l'APK ne fournit que des binaires ARM ; l'image `x86_64` les exécute via la
  traduction ARM d'Android, et le logcat signale
  `Unexpected CPU variant for x86: x86_64` ;
- le crash se répète à chaque relance tant que les données de l'application
  ne sont pas effacées.

Hypothèse (non prouvée sans code source) : une instruction ou un chemin du
runtime Go n'est pas correctement traduit par le pont ARM → x86_64 de
l'émulateur, ce qui produit un `SIGILL`. Sur un appareil ARM physique, le
problème ne devrait pas se produire, mais cela n'a pas été vérifié ici.

## Impact

- La campagne ne peut pas dépasser le consentement VPN sur émulateur
  `x86_64` : tous les cas TC-03 à TC-12 sont bloqués pour Psiphon.
- Après la première tentative, l'utilisateur de l'émulateur ne peut plus ouvrir
  l'application sans effacer ses données.
- Les testeurs et les fermes d'appareils virtuels `x86_64` sont les principales
  victimes ; un utilisateur sur téléphone ARM n'est probablement pas concerné.

## Contournement

`adb shell pm clear com.psiphon3` (ou réinstallation) pour retrouver un
démarrage, puis utiliser un appareil ARM réel ou une image système ARM pour
tester la connexion. C'est la solution retenue pour la suite de la campagne,
avec bascule vers Riseup VPN 1.7.1 (`x86_64`).

## Reproductibilité

4 sessions de crash indépendantes : 01:02, 01:17, 01:21 et 01:22 (deux
processus à chaque fois). Taux observé : **4/4**.

## Piste de correction (éditeur)

- publier un ABI `x86_64` pour les images de test, ou
- détecter l'absence d'ABI natif supporté au démarrage et afficher un message
  explicite au lieu de laisser le runtime mourir en `SIGILL` ;
- vérifier le comportement du runtime Go sous `libndk_translation` sur les
  images `google_apis` API 34.

## Note de honnêteté

Le crash a été observé uniquement sur émulateur `x86_64`. Rien ici ne permet
d'affirmer que Psiphon crashe sur un téléphone ARM ; la formulation « Psiphon
est cassé » serait abusive. Le bug est réel dans l'environnement décrit, et
cet environnement est celui que le plan de test impose.
