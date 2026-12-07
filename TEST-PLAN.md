# Plan de test — application VPN gratuite (Psiphon, Android)

> Campagne menée le 7 décembre 2026 sur émulateur, avec collecte de preuves
> par ADB. Les résultats réels, y compris les échecs, sont dans
> [`evidence/`](evidence/) et [`docs/rapport-campagne.md`](docs/rapport-campagne.md).
>
> **Note d'exécution.** Psiphon 2.5.13 n'embarque que des binaires ARM et
> crashe en `SIGILL` sur l'émulateur `x86_64` dès la première connexion
> ([BUG-01](docs/bugs/BUG-01-psiphon-sigill-emulateur-x86_64.md)). Les cas
> TC-03 à TC-12 ont donc été rejoués sur **Riseup VPN 1.7.1**, application
> libre équivalente (`x86_64`) ; seuls les cas portant explicitement sur
> Psiphon (onboarding, notifications) ont été observés sur Psiphon.

## 1. Objet

Vérifier qu'une application VPN gratuite grand public (Psiphon, APK officiel
`psiphon.ca`, puis Riseup VPN en repli) tient ses promesses minimales de
sécurité côté appareil : le tunnel s'établit, **tout** le trafic passe par
lui, il se démonte proprement, et l'application ne casse pas le réseau quand
on la met en arrière-plan, qu'on tourne l'écran ou qu'on la tue.

Ce n'est pas un audit de sécurité de Psiphon (pas d'analyse du chiffrement,
des serveurs, ni de la politique de logs). C'est une campagne de test
fonctionnelle et réseau, du point de vue de l'utilisateur.

## 2. Périmètre

### Dans le périmètre

| Domaine | Ce qui est testé |
| --- | --- |
| Installation | APK officiel, version, package, permissions demandées |
| Cycle de vie du tunnel | consentement `VpnService`, établissement, déconnexion, arrêt forcé |
| Routage | interface `tun`, table de routage, DNS annoncés |
| Robustesse | arrière-plan, rotation, mode avion, bascule Wi-Fi ↔ données cellulaires |
| Observabilité | logs logcat, traces de crash, captures d'écran |

### Hors périmètre

- Débit réel, latence, qualité de streaming.
- Choix des serveurs de sortie, contournement de censure, comparaison de protocoles.
- Sécurité du code, vulnérabilités, politique de confidentialité de l'éditeur.
- Appareils physiques : la campagne tourne sur émulateur (voir §6).
- iOS, desktop.

## 3. Environnement de test

| Élément | Valeur |
| --- | --- |
| Hôte | Windows 11, 16 Go+ RAM (voir `evidence/run-*/environnement.txt`) |
| Émulateur | AVD `vpnqa-api34`, image `system-images;android-34;google_apis;x86_64` |
| ADB | platform-tools 37.0.3 |
| Application | Psiphon 2.5.13 (APK officiel `psiphon.ca`, SHA-256 dans le rapport) ; repli : Riseup VPN 1.7.1 (`riseup.net`) |
| Réseau | connexion de l'hôte, partagée par l'émulateur (NAT) |
| Outils | `vpnqa` (ce dépôt), `adb logcat`, `ip`, `dumpsys connectivity` |

L'émulateur est utilisé parce que la campagne doit être reproductible par
n'importe qui, sans appareil physique. Ses limites sont documentées en §6.

## 4. Approche

Trois couches, dans cet ordre :

1. **Checks automatisés** (`python -m vpnqa run`) : installation, démarrage,
   existence du tunnel, route par défaut, DNS. Chaque check produit un
   `PASS`/`FAIL`/`WARN`/`SKIP` et un rapport JUnit, donc la campagne peut
   tourner en CI sur un émulateur.
2. **Snapshots horodatés** (`python -m vpnqa record --label ...`) : avant
   connexion, tunnel établi, après déconnexion, après incident. Chaque
   snapshot contient `ip link`, `ip route get 8.8.8.8`, `ip rule`,
   `dumpsys connectivity`, `dumpsys activity services`, `logcat`, capture
   d'écran et arbre UI. C'est la preuve brute, pas une reformulation.
3. **Exploration manuelle guidée** : mode avion, bascule Wi-Fi ↔ cellulaire,
   interaction avec le dialogue de consentement, comportement de l'UI
   pendant la connexion. Ce qui n'est pas automatisable de façon fiable est
   exécuté à la main et tracé dans les cas de test.

### Oracles

- Un tunnel annoncé par l'UI doit être visible dans `ip addr`
  (`tun*`) **et** la route vers une IP publique doit sortir par cette interface.
- Après déconnexion ou arrêt forcé, plus aucune interface `tun*` ne doit subsister.
- Aucun `FATAL EXCEPTION` ni `ANR in` dans logcat pendant le scénario.

### Sévérités

| Niveau | Définition |
| --- | --- |
| S1 — Bloquant | Fuite de trafic hors tunnel, réseau inutilisable après usage, crash au démarrage |
| S2 — Majeur | Tunnel qui ne s'établit pas, absence de reconnexion après coupure, tunnel zombie |
| S3 — Mineur | Libellés, états UI incohérents, absence de feedback pendant la connexion |
| S4 — Cosmétique | Alignement, traduction, texte tronqué |

## 5. Cas de test

Les 12 cas, leur précondition, leurs étapes et leur résultat attendu sont
dans [`docs/cas-de-test.md`](docs/cas-de-test.md). Correspondance avec
l'automatisation :

| Cas | Titre | Automatisé |
| --- | --- | --- |
| TC-01 | Installation et démarrage à froid | oui (`APP-01`, `APP-02`) |
| TC-02 | Consentement `VpnService` au premier lancement | partiel (détection du dialogue) |
| TC-03 | Établissement du tunnel | oui (`VPN-01`) |
| TC-04 | Tout le trafic sort par le tunnel | oui (`VPN-02`) |
| TC-05 | DNS servis par le tunnel | oui (`VPN-03`) |
| TC-06 | Déconnexion volontaire | oui (snapshot + `VPN-01` inversé) |
| TC-07 | Arrière-plan 20 s | oui (`LIF-01`) |
| TC-08 | Rotation d'écran pendant la connexion | oui (`LIF-02`) |
| TC-09 | Arrêt forcé pendant la connexion | oui (`VPN-04`) |
| TC-10 | Mode avion pendant la connexion | manuel |
| TC-11 | Bascule Wi-Fi → données cellulaires | manuel (simulé, §6) |
| TC-12 | Reconnexion après retour du réseau | manuel |

## 6. Limites connues et hypothèses

Ces limites sont volontairement explicites : les résultats ne valent que
dans ce cadre.

1. **Émulateur, pas de vrai matériel.** Le NAT de l'émulateur ne reproduit
   ni la latence radio, ni les changements de cellule, ni les politiques
   d'économie d'énergie des constructeurs (Doze, tueurs de tâches Xiaomi,
   Samsung, etc.). Un `PASS` ici ne garantit pas un `PASS` sur un téléphone.
2. **Bascule Wi-Fi ↔ 4G simulée.** L'émulateur n'a pas de modem : la
   bascule est reproduite avec `svc wifi disable` / `svc data enable`, ce qui
   coupe bien l'interface mais ne teste pas le handover réel.
3. **Pas d'interception TLS.** Psiphon protège son propre trafic et
   l'application n'expose pas de proxy ; l'analyse se limite à la couche
   réseau observable (interfaces, routes, DNS). Voir §8.4 de
   `docs/rapport-campagne.md` pour la tentative d'interception et son résultat.
4. **Un seul appareil, une seule version d'Android (API 34).** Pas de
   couverture multi-constructeurs.
5. **L'application est non instrumentée.** Aucun accès au code source : les
   constats sont des observations, pas des diagnostics internes.

## 7. Critères d'entrée et de sortie

**Entrée** : émulateur démarré, `adb devices` renvoie un appareil `device`,
APK installé, réseau de l'hôte fonctionnel.

**Sortie** : les 12 cas exécutés, chaque `FAIL` accompagné d'un rapport de
bug reproductible dans [`docs/bugs/`](docs/bugs/), les preuves brutes
versionnées, et un rapport de campagne qui liste aussi ce qui n'a pas pu
être vérifié.

## 8. Livrables

| Livrable | Emplacement |
| --- | --- |
| Plan de test | ce fichier |
| Cas de test (12) | `docs/cas-de-test.md` |
| Harnais automatisé | `vpnqa/`, 36 tests unitaires |
| Rapport de campagne | `docs/rapport-campagne.md` |
| Rapports de bug | `docs/bugs/BUG-*.md` |
| Preuves brutes | `evidence/run-<date>/` |
| Rapport JUnit | `evidence/run-<date>/junit.xml` |
