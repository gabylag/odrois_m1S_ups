# ODROID M1S UPS — intégration Home Assistant (custom_component)

Intégration non officielle pour le kit UPS Hardkernel du M1S, pour un
Home Assistant OS installé **directement sur la carte M1S**.

Protocole confirmé à partir du PDF officiel Hardkernel ("UPS Serial
Protocol", wiki.odroid.com/accessory/power_supply_battery/m1s_ups) et du
script `check_ups.sh` fourni avec le kit.

## Comment ça marche

Le kit UPS communique en USB-série (`/dev/ttyACM*`, **9600 bauds, 8N1**),
protocole texte à trames `@<CMD><DATA>#` :

```
HA  -> "@V0#"          HA  -> "@C0#"                HA  -> "@P0#"
UPS <- "@V3700#"       UPS <- "@CF1C0#"              UPS <- "@P---OFF#"
      (tension, mV)          (full=1, chrg=0                (accusé de
                               = charge complète)            réception)
```

Elle expose :
- **Tension batterie** (capteur, V)
- **Batterie** (capteur, % — interpolation linéaire entre les tensions
  "vide"/"pleine" configurables, par défaut 3300–4200 mV)
- **État chargeur** (capteur enum : en charge / charge complète / sur
  batterie / batterie retirée — via la requête `@C0#`)
- **Batterie faible** (binary_sensor, seuil par défaut 3550 mV — d'après
  le PDF, il reste alors ~9-10 min sous 2A)
- **Batterie critique** (binary_sensor, seuil par défaut 3350 mV — marge
  de sécurité au-dessus de la coupure matérielle forcée du kit à 3300 mV,
  confirmée dans le PDF)
- **Sur batterie / secteur coupé** (binary_sensor, dérivé de l'état
  chargeur "discharging" — c'est l'équivalent d'une perte secteur)
- **Batterie retirée** (binary_sensor, signale une batterie
  absente/débranchée)
- **Bouton "Notifier l'arrêt au kit UPS"** (envoie `@P0#`)

## Table de vérité de l'état chargeur (confirmée par check_ups.sh)

| full | chrg | État               |
|------|------|---------------------|
| 0    | 0    | Batterie retirée (erreur) |
| 0    | 1    | En charge           |
| 1    | 0    | Charge complète     |
| 1    | 1    | Sur batterie (décharge) |

## Pourquoi le bouton "Notifier l'arrêt"

Le kit UPS a besoin qu'on lui envoie `@P0#` pour savoir qu'un arrêt
**logiciel volontaire** a eu lieu. Ça lui permet de passer en sommeil
proprement et de redémarrer automatiquement au retour du secteur — au
lieu de compter uniquement sur sa coupure matérielle forcée sous 3300 mV
(qui reste de toute façon active en filet de sécurité, même si HA plante
ou que cette intégration est indisponible).

**Toujours appuyer sur ce bouton juste avant d'arrêter HAOS.**

## Limites connues

- Sur HAOS, l'accès direct au port série depuis le conteneur Core
  fonctionne pour la plupart des périphériques USB-série (c'est ainsi
  que fonctionnent des intégrations comme RFXtrx ou Insteon PLM). Si
  jamais `/dev/ttyACM0` n'est pas visible depuis Core, il faudra passer
  par un add-on dédié avec passthrough USB explicite — dis-moi si tu es
  dans ce cas.
- Les commandes de debug `R*#`/`B*#` (lecture seule de l'état des GPIO
  RESET/PWRBTN) sont utilisées à des fins de diagnostic (voir plus bas).
  `X` (reset watchdog) et `T` (test LED) restent inutilisées : elles ne
  servent qu'au firmware lui-même. L'intégration n'envoie jamais les
  variantes `R0#`/`R1#`/`B0#`/`B1#` qui piloteraient réellement ces
  broches (reset/appui bouton forcé).
- La configuration du seuil de démarrage après coupure (`@O#`) et du
  watchdog matériel (`@W#`) ne sont pas exposées côté HA pour l'instant
  — le kit garde ses valeurs par défaut (démarrage dès détection de
  charge, watchdog désactivé). Faisable à ajouter si besoin.

## Installation

1. Copie le dossier `custom_components/odroid_m1s_ups` dans
   `/config/custom_components/` de ton installation HAOS (via l'add-on
   Samba/SSH, ou le File Editor).
2. Redémarre Home Assistant.
3. Paramètres → Appareils et services → Ajouter une intégration →
   "ODROID M1S UPS". Le port série devrait être proposé dans la liste
   déroulante (sinon, saisie manuelle, généralement `/dev/ttyACM0`).
4. Une fois ajoutée, clique sur "Configurer" sur l'intégration pour
   ajuster le port série, la vitesse, les seuils de tension et
   l'intervalle de scrutation — sans avoir à supprimer/recréer
   l'intégration (utile si `/dev/ttyACM0` se renomme en `/dev/ttyACM1`
   après un reboot, par exemple).

## Journal batterie sur fichier (équivalent du UPS_TTY_LOG officiel)

Le script officiel Hardkernel (`check_ups.sh`) a une option `UPS_TTY_LOG`
pour écrire un journal texte horodaté (désactivée par défaut,
`UPS_TTY_LOG=""`). L'intégration reprend le même principe, en plus
robuste (rotation automatique pour ne pas grossir indéfiniment).

Pour l'activer : Paramètres → Appareils et services → ODROID M1S UPS →
Configurer → renseigne un chemin dans "Fichier journal batterie", par
exemple `/config/odroid_m1s_ups_battery.log`. Laisse vide pour désactiver
(comportement par défaut, comme le script officiel).

Une fois activé, une ligne CSV est ajoutée à **chaque scrutation**
(intervalle réglable dans les mêmes options — le réduire temporairement,
ex. à 5s, donne un historique plus fin autour d'un événement) :

```
timestamp,voltage_mv,charger_state,is_low,is_critical,is_on_battery,reset_gpio,pwrbtn_gpio
2026-08-29T17:36:50+02:00,3820,discharging,False,False,True,high,high
2026-08-29T17:37:20+02:00,3910,charging,False,False,False,low,high
```

Rotation automatique : 5 Mo par fichier, 3 fichiers d'archive conservés
(`.log`, `.log.1`, `.log.2`, `.log.3`).

Pour consulter le fichier : addon "Terminal & SSH" ou "File editor" sur
HAOS, puis par exemple :

```bash
tail -f /config/odroid_m1s_ups_battery.log
# ou, pour se concentrer sur une fenêtre de temps précise :
grep "2026-08-29T17:3" /config/odroid_m1s_ups_battery.log
```

C'est le complément naturel des logs `WARNING` de transition RESET/PWRBTN
décrits ci-dessous : les logs HA donnent l'alerte au moment où ça se
produit, ce fichier donne la courbe de tension complète avant/pendant/
après pour comprendre le contexte.

## Dépannage : micro-coupure au retour du secteur

Symptôme observé : la coupure secteur elle-même se passe bien (le M1S
continue de tourner sur batterie sans interruption), mais **au retour du
secteur, le système s'éteint puis se rallume**.

Plusieurs éléments de la documentation officielle Hardkernel éclairent ce
comportement :

1. **C'est documenté comme un comportement automatique du kit, pas un
   bug côté intégration** : le wiki indique explicitement que dès que le
   secteur revient, le kit UPS redonne l'alimentation puis déclenche
   lui-même un "power-on event" automatique. Ce déclenchement passe par
   les broches **RESET** et **PWRBTN** du connecteur 14 broches, câblées
   directement sur les broches de contrôle du M1S (cf. le bloc "Target
   Power Control GPIO (RESET, PWRBTN)" du schéma-bloc et le firmware flow
   chart, section "Restart condition (Power restored)").

2. **Hypothèse la plus probable — décalage entre le scénario par défaut
   et notre configuration** : le scénario par défaut d'Hardkernel (leur
   script `check_ups.sh`) éteint le M1S très tôt lors d'une coupure
   (dès 3550 mV par défaut), donc quand le secteur revient, le M1S est
   *réellement* éteint et le "power-on event" est légitime. Notre
   intégration, elle, laisse volontairement le M1S tourner sur batterie
   jusqu'au seuil critique (3350 mV par défaut, bien plus bas) — donc la
   plupart du temps, le M1S est encore allumé quand le secteur revient.
   Si le kit envoie quand même son impulsion RESET/PWRBTN "de série"
   au retour secteur sans vérifier si la cible est déjà sous tension,
   ça expliquerait un redémarrage impromptu d'un système qui n'avait
   pourtant jamais été coupé.

3. **Hypothèse alternative — bug matériel connu, corrigé en partie par
   le firmware** : le changelog firmware du kit mentionne explicitement
   un bug de "power on/off loop" en v0.4/v0.5, causé par un seuil de
   redémarrage trop proche du seuil de coupure forcée, et un souci
   d'auto power-on qui ne fonctionnait pas correctement après décharge
   complète (corrigé en v0.5, puis un souci de boucle infinie de boot
   introduit par erreur en v0.5 et corrigé en v0.6). Si ton kit tourne
   sur un firmware antérieur à V0-6, une mise à jour vaut le coup
   d'être testée. La version firmware du kit est maintenant visible
   sur la page de l'appareil dans Home Assistant (Paramètres →
   Appareils et services → ODROID M1S UPS → l'appareil lui-même,
   champ "Version du micrologiciel").

4. **À exclure en premier, car c'est le plus facile à vérifier** :
   si la coupure secteur a duré assez longtemps pour que la tension
   s'approche du seuil critique configuré, il est possible que
   l'automatisation que je t'ai proposée (bouton "Notifier l'arrêt" +
   `hassio.host_shutdown`) se soit déclenchée à peu près au moment où
   le secteur est revenu — ce qui donnerait exactement l'impression
   d'un "retour secteur = redémarrage", alors qu'il s'agit en réalité
   de ta propre automatisation. Les nouveaux logs ci-dessous permettent
   de trancher.

### Nouveaux logs pour identifier la cause exacte

Cette version ajoute deux capteurs de diagnostic et trois logs, visibles
**sans activer le mode debug** :

- Deux capteurs "État GPIO RESET (diagnostic)" et "État GPIO PWRBTN
  (diagnostic)" — lecture directe et en lecture seule (commande `@R*#` /
  `@B*#`, documentée comme fonction debug du protocole) de l'état actuel
  des deux broches qui pilotent physiquement l'extinction/le redémarrage
  du M1S. **Important** : l'intégration n'envoie jamais `@R0#`/`@R1#`/
  `@B0#`/`@B1#` (qui piloteraient réellement ces broches) — uniquement
  `*`, qui est documenté comme ne modifiant rien.
- `WARNING` à chaque changement d'état de l'une de ces deux broches — le
  signal le plus direct pour confirmer que c'est le kit UPS qui pulse
  RESET ou PWRBTN (par exemple au retour secteur).
- `INFO` à chaque changement d'état chargeur (ex: `discharging ->
  charging`), avec la tension au moment de la transition.
- `WARNING` à chaque franchissement du seuil critique (atteint/quitté),
  avec la tension.

Pour les consulter : Paramètres → Système → Journaux, ou
`ha core logs` / `/config/home-assistant.log`, en filtrant sur
`odroid_m1s_ups`.

La prochaine fois que le problème se produit, regarde si le
redémarrage coïncide dans le temps avec :
- une ligne `broche RESET : ... -> ...` ou `broche PWRBTN : ... -> ...`
  juste avant/pendant le redémarrage (→ c'est bien le kit UPS qui pilote
  ces broches, ça confirme le comportement matériel décrit aux points
  1-3 ci-dessus) ;
- une ligne `seuil critique atteint` peu avant le retour secteur
  (→ c'est ton automatisation qui a agi, pas le kit) ;
- ou l'absence des deux (→ à creuser plus finement avec le mode debug
  ci-dessous, la cause serait alors ailleurs, ex: brownout de
  l'alimentation du M1S lui-même pendant la bascule secteur/batterie).

Note sur la polarité High/Low de ces deux broches : le protocole
officiel ne précise pas si "High" signifie broche active (reset/appui
bouton simulé) ou inactive. D'après le nommage du schéma électronique
(signaux `RESET_H`/`PWRBTN_H` pilotant des transistors), l'hypothèse la
plus probable est que **High = broche activement tirée basse côté M1S
par le kit** (donc "actif") et **Low = état de repos**, mais ce n'est
pas confirmé noir sur blanc dans le PDF — les capteurs affichent
volontairement l'état brut plutôt qu'un statut "problème" pour éviter
d'afficher une interprétation potentiellement inversée. Ce qui compte
pour le diagnostic, c'est la *transition*, pas la valeur absolue.

Pour un diagnostic plus fin (trames série brutes échangées), active le
mode debug pour cette intégration dans `configuration.yaml` :

```yaml
logger:
  logs:
    custom_components.odroid_m1s_ups: debug
```

Si les logs confirment l'hypothèse 2 ou 3 (comportement du kit
lui-même), il n'y a malheureusement pas de commande série documentée
pour désactiver ce "power-on event" automatique côté logiciel — c'est
piloté en interne par le firmware du MCU. Les leviers possibles seraient
alors : mettre à jour le firmware (vois "Firmware Releases" et "How to
update UPS firmware" dans le PDF Hardkernel), ou contacter le support
Hardkernel/le forum ODROID avec la version firmware et la description
du symptôme.



```yaml
alias: "UPS M1S - Arrêt propre sur batterie critique"
trigger:
  - platform: state
    entity_id: binary_sensor.odroid_m1s_ups_battery_critical
    to: "on"
condition: []
action:
  - service: notify.persistent_notification
    data:
      title: "UPS M1S"
      message: "Batterie critique, arrêt de Home Assistant OS en cours."
  - service: button.press
    target:
      entity_id: button.odroid_m1s_ups_notifier_l_arret_au_kit_ups
  - delay: "00:00:02"
  - service: hassio.host_shutdown
mode: single
```

`hassio.host_shutdown` n'est disponible que si le Supervisor tourne (ce
qui est le cas ici, HAOS). Le petit délai après `button.press` laisse le
temps à la trame `@P0#` d'être traitée par le MCU avant que HA ne
s'arrête.

## Automatisation optionnelle — alerte sur coupure secteur

```yaml
alias: "UPS M1S - Alerte coupure secteur"
trigger:
  - platform: state
    entity_id: binary_sensor.odroid_m1s_ups_sur_batterie_secteur_coupe
    to: "on"
action:
  - service: notify.mobile_app_ton_telephone
    data:
      title: "Coupure secteur"
      message: "Le M1S tourne sur batterie UPS."
mode: single
```
