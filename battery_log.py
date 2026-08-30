"""Journal fichier CSV pour l'historique batterie/GPIO du kit UPS M1S.

Équivalent du UPS_TTY_LOG du script officiel Hardkernel (check_ups.sh) :
désactivé par défaut (chemin vide), activable via un chemin de fichier
dans les options de l'intégration. Contrairement au script officiel, ce
journal tourne (rotation automatique) pour ne pas grossir indéfiniment.
"""
from __future__ import annotations

import logging
import logging.handlers
import os

CSV_HEADER = (
    "timestamp,voltage_mv,charger_state,is_low,is_critical,"
    "is_on_battery,reset_gpio,pwrbtn_gpio"
)

MAX_BYTES = 5 * 1024 * 1024  # 5 Mo par fichier
BACKUP_COUNT = 3  # + 3 fichiers .1 .2 .3 en rotation


class BatteryFileLogger:
    """Écrit une ligne CSV horodatée à chaque relevé, dans un fichier dédié.

    Toutes les opérations (construction, écriture, fermeture) font de l'I/O
    disque bloquante : à n'appeler que depuis un executor
    (hass.async_add_executor_job), jamais directement depuis la boucle
    asyncio de Home Assistant.
    """

    def __init__(self, path: str) -> None:
        self._path = path
        is_new = (not os.path.exists(path)) or os.path.getsize(path) == 0

        # Logger dédié (distinct du logger principal de l'intégration) pour
        # ne pas mélanger ce flux haute fréquence avec le journal HA normal.
        self._logger = logging.getLogger(f"odroid_m1s_ups.battery_log.{path}")
        self._logger.setLevel(logging.INFO)
        self._logger.propagate = False

        self._handler = logging.handlers.RotatingFileHandler(
            path, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
        )
        self._handler.setFormatter(logging.Formatter("%(message)s"))
        self._logger.addHandler(self._handler)

        if is_new:
            self._logger.info(CSV_HEADER)

    def log(
        self,
        timestamp: str,
        voltage_mv: int,
        charger_state: str,
        is_low: bool,
        is_critical: bool,
        is_on_battery: bool,
        reset_gpio: str | None,
        pwrbtn_gpio: str | None,
    ) -> None:
        """Ajoute une ligne CSV. Bloquant — à appeler via un executor."""
        self._logger.info(
            "%s,%d,%s,%s,%s,%s,%s,%s",
            timestamp,
            voltage_mv,
            charger_state,
            is_low,
            is_critical,
            is_on_battery,
            reset_gpio or "",
            pwrbtn_gpio or "",
        )

    def close(self) -> None:
        """Ferme proprement le fichier. Bloquant — à appeler via un executor."""
        self._logger.removeHandler(self._handler)
        self._handler.close()
