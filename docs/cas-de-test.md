# Cas de test — VPN gratuit Android (Psiphon, puis Riseup VPN)

12 cas couvrant le cycle de vie du tunnel et la robustesse côté appareil.
Les résultats de la campagne sont dans
[`rapport-campagne.md`](rapport-campagne.md), les preuves brutes dans
[`../evidence/`](../evidence/).

> **Note d'exécution.** Ces cas ont été écrits pour Psiphon 2.5.13. Sur
> l'émulateur `x86_64`, Psiphon crashe dès la première connexion
> ([BUG-01](bugs/BUG-01-psiphon-sigill-emulateur-x86_64.md)) : les cas TC-03
> à TC-12 ont été exécutés sur Riseup VPN 1.7.1. Les étapes nominales sont
> identiques (un bouton de connexion, un état affiché, un tunnel `tun*`) ;
> seuls les libellés d'interface diffèrent.

Conventions : **PA** = précondition, **ET** = étapes, **RA** = résultat
attendu, **Auto** = check automatisé correspondant (`python -m vpnqa run`).

Sur l'image système utilisée, `ip -o link show` et `ip link` renvoient
`request send failed: Permission denied` ; les relevés se font avec
`ip addr`.

---

## TC-01 — Installation et démarrage à froid

**PA** : émulateur démarré (`adb devices` -> `device`), APK officiel téléchargé.
**ET**
1. `adb install -r psiphon.apk`
2. `adb shell monkey -p com.psiphon3 -c android.intent.category.LAUNCHER 1`
3. Attendre 3 s, relever l'activité au premier plan.

**RA** : installation sans erreur, l'activité principale de Psiphon est au
premier plan, aucun `FATAL EXCEPTION` dans logcat.
**Auto** : `APP-01`, `APP-02`. **Sévérité si échec** : S1.

---

## TC-02 — Consentement `VpnService` au premier lancement

**PA** : application fraîchement installée (données vierges).
**ET**
1. Lancer l'application, appuyer sur le bouton de connexion.
2. Observer le dialogue système « Connection request ».

**RA** : Android affiche le dialogue de consentement une seule fois, avec le
nom de l'application et l'avertissement sur l'interception du trafic. Un refus
laisse l'application dans un état utilisable (pas de boucle de dialogue, pas
de crash).
**Auto** : partiel — le harnais détecte et peut cliquer `OK`/`Allow`
(`--connect`). Le refus est vérifié à la main.
**Sévérité si échec** : S2.

---

## TC-03 — Établissement du tunnel

**PA** : consentement accordé, réseau de l'hôte actif.
**ET**
1. Appuyer sur « Start ».
2. Attendre l'état « connecté » dans l'UI (max 40 s).
3. `adb shell ip -o link show`.

**RA** : une interface `tun*` apparaît, l'UI passe à l'état connecté et
affiche l'IP publique de sortie.
**Auto** : `VPN-01`. **Sévérité si échec** : S2.

---

## TC-04 — Tout le trafic sort par le tunnel

**PA** : tunnel établi (TC-03).
**ET**
1. `adb shell ip route get 8.8.8.8`
2. `adb shell ip rule show`
3. Comparer l'interface de sortie avec celle d'avant connexion.

**RA** : la route par défaut des applications passe par `dev tun*`, pas par
`wlan0`/`radio0`. La règle `uidrange` de l'application VPN elle-même peut
sortir directement : c'est normal (sinon boucle).
**Auto** : `VPN-02`. **Sévérité si échec** : S1 (fuite).

---

## TC-05 — DNS servis par le tunnel

**PA** : tunnel établi.
**ET**
1. `adb shell dumpsys connectivity | grep -A2 DnsAddresses`
2. Vérifier que le réseau `TRANSPORT_VPN` annonce des serveurs DNS.

**RA** : les résolutions passent par les DNS du réseau VPN, pas par ceux de
l'opérateur. Aucun `DnsAddresses` du réseau Wi-Fi/cellulaire ne reste actif.
**Auto** : `VPN-03`. **Sévérité si échec** : S1 (fuite DNS).

---

## TC-06 — Déconnexion volontaire

**PA** : tunnel établi.
**ET**
1. Appuyer sur « Stop » / l'interrupteur de connexion.
2. Attendre 5 s.
3. `adb shell ip -o link show` et `ip route get 8.8.8.8`.

**RA** : l'interface `tun*` disparaît, le trafic ressort par l'interface
physique, aucun `FATAL EXCEPTION`, l'UI revient à l'état déconnecté.
**Auto** : snapshot `record --label` + `VPN-01` inversé (testé à la main).
**Sévérité si échec** : S2.

---

## TC-07 — Arrière-plan 20 s

**PA** : tunnel établi.
**ET**
1. `adb shell pidof <package>` (PID initial).
2. `adb shell input keyevent KEYCODE_HOME`.
3. Attendre 20 s, relever le PID et `ip addr`.

**RA** : le processus survit (ou redémarre proprement) et le tunnel reste
établi ; le retour au premier plan retrouve l'état connecté.
**Auto** : `LIF-01`. **Sévérité si échec** : S2.

---

## TC-08 — Rotation d'écran pendant la connexion

**PA** : tunnel établi, activité au premier plan.
**ET**
1. Forcer `user_rotation 1` (paysage), attendre 3 s.
2. Revenir en portrait.
3. Vérifier l'activité au premier plan et logcat.

**RA** : l'activité est recréée sans perdre la connexion, aucun crash,
l'état affiché reste cohérent.
**Auto** : `LIF-02`. **Sévérité si échec** : S3.

---

## TC-09 — Arrêt forcé pendant la connexion

**PA** : tunnel établi.
**ET**
1. `adb shell am force-stop <package>`.
2. Attendre 3 s.
3. `adb shell ip -o link show`, `ip route get 8.8.8.8`.

**RA** : le tunnel est démonté (le système doit reprendre la main), le réseau
redevient utilisable sans redémarrage.
**Auto** : `VPN-04`. **Sévérité si échec** : S1 si le réseau reste cassé,
S2 si un `tun*` orphelin subsiste.

---

## TC-10 — Mode avion pendant la connexion

**PA** : tunnel établi.
**ET**
1. `adb shell cmd connectivity airplane-mode enable`.
2. Attendre 10 s, relever l'état UI et logcat.
3. `adb shell cmd connectivity airplane-mode disable`.
4. Attendre 30 s.

**RA** : l'application affiche un état déconnecté/en attente (pas de spinner
infini), puis se reconnecte d'elle-même au retour du réseau, ou propose une
action explicite.
**Auto** : manuel. **Sévérité si échec** : S2.

---

## TC-11 — Bascule Wi-Fi -> données cellulaires

**PA** : tunnel établi sur Wi-Fi.
**ET**
1. `adb shell svc wifi disable` (coupe l'interface Wi-Fi).
2. Attendre 15 s, relever l'état UI, `ip addr`, logcat.
3. `adb shell svc wifi enable`.

**RA** : la connexion survit ou se rétablit automatiquement ; si elle tombe,
l'UI le dit clairement et le tunnel ne reste pas affiché comme actif.
**Auto** : manuel (bascule simulée, cf. limites du plan de test).
**Sévérité si échec** : S2.

---

## TC-12 — Reconnexion après retour du réseau

**PA** : suite à TC-10 ou TC-11, réseau revenu.
**ET**
1. Attendre 30 s sans interaction.
2. Vérifier `ip addr` et l'état UI.
3. Si aucune reconnexion, appuyer sur le bouton de connexion et relever le
   temps de rétablissement.

**RA** : reconnexion automatique, ou reconnexion manuelle en un seul geste,
sans redémarrage de l'application ; aucun état UI bloqué sur « connexion en
cours ».
**Auto** : manuel. **Sévérité si échec** : S2.
