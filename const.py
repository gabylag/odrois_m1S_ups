"""Constantes pour l'intégration ODROID M1S UPS."""
import re

DOMAIN = "odroid_m1s_ups"

CONF_SERIAL_PORT = "serial_port"
CONF_BAUDRATE = "baudrate"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_EMPTY_VOLTAGE_MV = "empty_voltage_mv"
CONF_FULL_VOLTAGE_MV = "full_voltage_mv"
CONF_LOW_VOLTAGE_MV = "low_voltage_mv"
CONF_CRITICAL_VOLTAGE_MV = "critical_voltage_mv"
CONF_LOG_FILE_PATH = "log_file_path"

# Confirmé par le script officiel Hardkernel (check_ups.sh) :
# stty -F ${UPS_TTY_NODE} 9600 raw -echo
DEFAULT_BAUDRATE = 9600
DEFAULT_SCAN_INTERVAL = 30  # secondes
# Valeurs par défaut issues du wiki/PDF Hardkernel :
# - la carte force l'extinction matérielle sous 3300 mV (confirmé, en rouge dans le wiki)
# - le script officiel se déclenche par défaut à 3550 mV (CONFIG_POWEROFF_BATTERY_LEVEL)
# - une cellule 18650 pleine tourne autour de 4200-4300 mV (BATTERY_LEVEL_FULL=4300)
DEFAULT_EMPTY_VOLTAGE_MV = 3300
DEFAULT_FULL_VOLTAGE_MV = 4200
DEFAULT_LOW_VOLTAGE_MV = 3550
DEFAULT_CRITICAL_VOLTAGE_MV = 3350  # marge de sécurité au-dessus de la coupure matérielle (3300 mV)
# Vide = désactivé, comme le UPS_TTY_LOG="" du script officiel Hardkernel.
DEFAULT_LOG_FILE_PATH = ""

# --- Protocole série du kit M1S_UPS (documenté dans le PDF Hardkernel, table
# "UPS Serial Protocol") -----------------------------------------------------
# Trames requête : "@<CMD><DATA>#"   ex: "@V0#"
# Trames réponse : "@<CMD><DATA...>#" ex: "@V3700#"
#
# Tension batterie :
#   -> "@V0#"            <- "@V<mV>#"                 ex: "@V3700#"
# État chargeur :
#   -> "@C0#"            <- "@CF<full 1/0>C<chrg 1/0>#" ex: "@CF1C0#"
#     full=0,chrg=0 -> erreur (batterie retirée)
#     full=0,chrg=1 -> en charge
#     full=1,chrg=0 -> charge complète
#     full=1,chrg=1 -> décharge (= sur batterie, secteur coupé)
# Notification d'arrêt logiciel (à envoyer AVANT l'arrêt de HAOS pour que le
# kit passe en sommeil proprement et redémarre automatiquement au retour secteur) :
#   -> "@P0#"            <- "@P---OFF#"
# Version firmware :
#   -> "@F0#"            <- "@FV<maj>-<min>#"          ex: "@FV0-6#"
# État des broches de contrôle RESET / PWRBTN (commandes DEBUG documentées) :
#   -> "@R*#" (lecture seule, ne modifie rien) <- "@R<1/0>#"  1=High, 0=Low
#   -> "@B*#" (lecture seule, ne modifie rien) <- "@B<1/0>#"  1=High, 0=Low
# ATTENTION : n'envoyer QUE "*" comme donnée pour ces deux commandes.
# Envoyer "0" ou "1" pilote réellement la broche (reset/appui bouton forcé
# sur le M1S) — c'est documenté comme fonction de debug du firmware, à ne
# jamais déclencher depuis le polling normal de l'intégration.
CMD_QUERY_VOLTAGE = b"@V0#"
RE_VOLTAGE_RESPONSE = re.compile(rb"@V(\d+)#")

CMD_QUERY_CHARGER = b"@C0#"
RE_CHARGER_RESPONSE = re.compile(rb"@CF(\d)C(\d)#")

CMD_NOTIFY_POWEROFF = b"@P0#"
RE_POWEROFF_RESPONSE = re.compile(rb"@P.*OFF#")

CMD_QUERY_FIRMWARE = b"@F0#"
RE_FIRMWARE_RESPONSE = re.compile(rb"@F(V\d+-\d+)#")

CMD_QUERY_RESET_GPIO = b"@R*#"
RE_RESET_GPIO_RESPONSE = re.compile(rb"@R(\d)#")

CMD_QUERY_PWRBTN_GPIO = b"@B*#"
RE_PWRBTN_GPIO_RESPONSE = re.compile(rb"@B(\d)#")

ATTR_VOLTAGE_MV = "voltage_mv"

CHARGER_STATE_ERROR = "battery_removed"
CHARGER_STATE_CHARGING = "charging"
CHARGER_STATE_FULL = "full_charged"
CHARGER_STATE_DISCHARGING = "discharging"

GPIO_STATE_HIGH = "high"
GPIO_STATE_LOW = "low"
