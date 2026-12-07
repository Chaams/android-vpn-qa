# BUG-02 — Psiphon : « Notification Permission Needed » s'affiche alors que la connexion démarre, et connecte après un second refus

| Champ | Valeur |
| --- | --- |
| Sévérité | **S3 — mineur** (incohérence d'état et de discours, friction) |
| Statut | Reproduit 2 fois (campagne initiale et reproduction contrôlée) |
| Produit | Psiphon 2.5.13 (`com.psiphon3`) |
| Environnement | Émulateur Android 14 / API 34 `x86_64`, permission `POST_NOTIFICATIONS` refusée |
| Découvert | 2026-12-07 à 01:01, reproduit à 01:24 |

## Résumé

Quand la permission notifications a été refusée, appuyer sur le contrôle de
connexion affiche un dialogue bloquant **« Notification Permission Needed »**
qui affirme que l'application « needs permission to show connection status and
errors while VPN is running ». Pourtant :

1. le contrôle situé derrière le dialogue affiche déjà **« Stop »**, donc
   l'application se considère en cours de connexion avant toute réponse ;
2. appuyer sur **OK** relance le dialogue système de permission ;
3. refuser une seconde fois **n'empêche pas** le service VPN de démarrer :
   `com.psiphon3:vpn` est lancé juste après, puis crashe pour la raison du
   BUG-01.

Le message présente donc comme obligatoire une permission dont l'absence
n'empêche pas la connexion, et il interrompt une action déjà engagée.

## Préconditions

- Application fraîchement installée ou données effacées (`pm clear`).
- Onboarding terminé, permission notifications **refusée** (une ou deux fois).
- Consentement `VpnService` accordé.

## Étapes de reproduction

1. `adb shell pm clear com.psiphon3`
2. Lancer l'application, dérouler l'onboarding : « Start » → « Continue » →
   « Continue » (écran « Notifications keep Psiphon working »).
3. Au dialogue système « Allow Psiphon to send you notifications? », choisir
   **Don't allow**.
4. Sur l'écran principal, faire glisser le contrôle de connexion
   (`input swipe 130 2192 780 2192 400`).
5. Observer le dialogue « Notification Permission Needed ».
6. Appuyer sur **OK**, puis refuser de nouveau la permission système.
7. Relever l'état de l'application et logcat.

## Résultat attendu

Deux comportements cohérents sont acceptables :

- si la permission est réellement nécessaire : la connexion ne démarre pas,
  le dialogue explique comment l'accorder (lien vers les réglages), et l'état
  reste « déconnecté » ;
- si elle est optionnelle : aucun dialogue bloquant, la connexion démarre, et
  l'absence de notifications est signalée sans interrompre le flux.

## Résultat obtenu

- Étape 5 : dialogue affiché par-dessus l'écran de connexion, dont le contrôle
  indique **« Stop »** (`41-psiphon-dialogue-notifications.png`, 01:24:33).
- Étape 6 : **OK** ouvre une seconde fois le dialogue système
  (`43-psiphon-seconde-demande.png`, 01:25:00). Un premier refus avait déjà eu
  lieu à 01:23:56 (`39-psiphon-notifications-refusees.png`).
- Étape 6 (suite) : après le second refus, le service VPN démarre quand même :

  ```text
  01:25:08.754 F libc: Fatal signal 4 (SIGILL) ... pid 12315 (om.psiphon3:vpn)
  01:25:09.983 I ActivityManager: Start proc 12389:com.psiphon3:vpn/u0a192
              for service {com.psiphon3/ca.psiphon.library.PsiphonVpnService}
  ```

  (`45-logcat-second-refus.txt`). Le crash est le BUG-01 ; ce qui compte ici
  est que le service a bien été démarré sans la permission prétendument
  nécessaire.
- Appuyer sur **Annuler** à l'étape 5 laisse au contraire l'application
  déconnectée, sans tentative de connexion (`42-psiphon-apres-cancel.png`) :
  le dialogue n'est donc pas purement informatif, il conditionne l'action.

## Preuves

| Fichier | Moment | Contenu |
| --- | --- | --- |
| `03d-notifications-refusees.png` | 01:00:17 | refus initial, retour à l'écran principal |
| `05-dialogue-systeme-vpn.png` | 01:01:06 | même dialogue, contrôle « Stop » derrière |
| `06-permission-relancee.png` | 01:01:25 | OK → dialogue système relancé |
| `39-psiphon-notifications-refusees.png` | 01:23:56 | reproduction : refus |
| `41-psiphon-dialogue-notifications.png` | 01:24:33 | reproduction : dialogue + « Stop » |
| `42-psiphon-apres-cancel.png` | 01:24:46 | Annuler → resté déconnecté |
| `43-psiphon-seconde-demande.png` | 01:25:00 | OK → seconde demande système |
| `44-psiphon-apres-second-refus.png` | 01:25:13 | après le refus : application crashée |
| `45-logcat-second-refus.txt` | 01:25:08 | démarrage du service VPN malgré le refus |

## Analyse

- Le libellé « needs permission » est contredit par le comportement observé :
  la connexion démarre sans la permission. Le texte de l'écran d'onboarding
  était d'ailleurs plus prudent (« won't work properly without them »).
- Le contrôle derrière le dialogue passe à « Stop » avant la réponse de
  l'utilisateur : l'état « connexion en cours » est affiché alors qu'un
  dialogue bloquant est au premier plan, ce qui est contradictoire.
- Annuler interrompt la tentative, OK la poursuit : le dialogue joue le rôle
  d'une étape de consentement déguisée, sans indiquer clairement ce que
  deviennent les notifications refusées.
- Ces constats sont des observations d'UI et de logcat ; l'enchaînement exact
  dans le code n'est pas vérifiable sans source.

## Impact

- Friction et confusion au premier lancement pour tout utilisateur qui refuse
  les notifications : deux dialogues successifs, puis une connexion qui
  démarre malgré le refus.
- Support : impossible de savoir si la permission est requise, recommandée ou
  purement cosmétique.
- Pas de perte de données ni de fuite ; le bug est classé S3.

## Reproductibilité

2/2 : une fois pendant la campagne (01:01), une fois en reproduction
contrôlée après `pm clear` (01:24). Le second refus a été fait explicitement
lors de la reproduction.

## Piste de correction (éditeur)

- Décider si la permission est requise :
  - requise → bloquer avant de démarrer le service, avec un bouton
    « Ouvrir les réglages » ;
  - optionnelle → retirer le dialogue et connecter directement.
- Ne pas afficher « Stop » avant que l'utilisateur ait répondu au dialogue.
- Aligner le texte sur le comportement réel et sur le discours de l'onboarding.
