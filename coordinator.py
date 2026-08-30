"""Coordinator pour le kit ODROID M1S UPS."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .battery_log import BatteryFileLogger
from .const import (
    CHARGER_STATE_CHARGING,
    CHARGER_STATE_DISCHARGING,
    CHARGER_STATE_ERROR,
    CHARGER_STATE_FULL,
    DOMAIN,
    GPIO_STATE_HIGH,
    GPIO_STATE_LOW,
)
from .serial_client import M1sUpsClient, M1sUpsSerialError

_LOGGER = logging.getLogger(__name__)


@dataclass
class M1sUpsData:
    """Instantané des données lues sur le kit UPS."""

    voltage_mv: int
    percentage: float
    is_low: bool
    is_critical: bool
    charger_state: str
    is_on_battery: bool  # secteur coupé, alimentation sur batterie
    is_battery_removed: bool
    reset_gpio_state: str | None  # "high" / "low", None si non lu
    pwrbtn_gpio_state: str | None


class M1sUpsCoordinator(DataUpdateCoordinator[M1sUpsData]):
    """Coordinateur d'interrogation du kit UPS."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: M1sUpsClient,
        scan_interval: int,
        empty_mv: int,
        full_mv: int,
        low_mv: int,
        critical_mv: int,
        log_file_path: str = "",
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self._client = client
        self._empty_mv = empty_mv
        self._full_mv = full_mv
        self._low_mv = low_mv
        self._critical_mv = critical_mv
        self._log_file_path = log_file_path
        self._battery_logger: BatteryFileLogger | None = None
        self.firmware_version: str | None = None
        self._last_charger_state: str | None = None
        self._last_is_critical: bool | None = None
        self._last_reset_state: str | None = None
        self._last_pwrbtn_state: str | None = None

    async def async_setup_battery_log(self) -> None:
        """Ouvre le fichier de log CSV si un chemin est configuré (I/O bloquante -> executor)."""
        if not self._log_file_path:
            return
        try:
            self._battery_logger = await self.hass.async_add_executor_job(
                BatteryFileLogger, self._log_file_path
            )
            _LOGGER.info(
                "Kit UPS M1S — journal batterie activé : %s", self._log_file_path
            )
        except OSError as err:
            _LOGGER.warning(
                "Impossible d'ouvrir le fichier de log batterie (%s): %s",
                self._log_file_path,
                err,
            )
            self._battery_logger = None

    async def async_close_battery_log(self) -> None:
        """Ferme proprement le fichier de log CSV, s'il est ouvert."""
        if self._battery_logger is not None:
            await self.hass.async_add_executor_job(self._battery_logger.close)
            self._battery_logger = None

    async def async_fetch_firmware_version(self) -> None:
        """Récupère la version F/W une seule fois (pour le diagnostic / device info)."""
        try:
            self.firmware_version = await self._client.async_read_firmware_version()
            _LOGGER.info("Kit UPS M1S — version firmware : %s", self.firmware_version)
        except M1sUpsSerialError as err:
            _LOGGER.warning("Impossible de lire la version firmware du kit UPS: %s", err)

    async def _async_read_gpio_states(self) -> tuple[str | None, str | None]:
        """Lit l'état des broches RESET/PWRBTN (lecture seule, commande '*').

        Non bloquant pour le reste du polling : une erreur ici est juste
        loggée, elle ne fait pas échouer la mise à jour des autres capteurs.
        """
        reset_state: str | None = None
        pwrbtn_state: str | None = None
        try:
            reset_high = await self._client.async_read_reset_gpio()
            reset_state = GPIO_STATE_HIGH if reset_high else GPIO_STATE_LOW
        except M1sUpsSerialError as err:
            _LOGGER.debug("Lecture GPIO RESET impossible: %s", err)
        try:
            pwrbtn_high = await self._client.async_read_pwrbtn_gpio()
            pwrbtn_state = GPIO_STATE_HIGH if pwrbtn_high else GPIO_STATE_LOW
        except M1sUpsSerialError as err:
            _LOGGER.debug("Lecture GPIO PWRBTN impossible: %s", err)
        return reset_state, pwrbtn_state

    async def _async_update_data(self) -> M1sUpsData:
        try:
            voltage_mv = await self._client.async_read_voltage_mv()
            full, chrg = await self._client.async_read_charger_state()
        except M1sUpsSerialError as err:
            raise UpdateFailed(str(err)) from err

        reset_state, pwrbtn_state = await self._async_read_gpio_states()

        # Table de vérité confirmée par check_ups.sh (script officiel Hardkernel) :
        #   full=0, chrg=0 -> batterie retirée / erreur
        #   full=0, chrg=1 -> en charge
        #   full=1, chrg=0 -> charge complète
        #   full=1, chrg=1 -> décharge (sur batterie, secteur coupé)
        if not chrg and not full:
            charger_state = CHARGER_STATE_ERROR
        elif chrg and full:
            charger_state = CHARGER_STATE_DISCHARGING
        elif not chrg:
            charger_state = CHARGER_STATE_CHARGING
        else:
            charger_state = CHARGER_STATE_FULL

        span = max(self._full_mv - self._empty_mv, 1)
        pct = (voltage_mv - self._empty_mv) / span * 100
        percentage = round(min(max(pct, 0), 100), 1)
        is_critical = voltage_mv <= self._critical_mv

        # Logs de transition : volontairement en INFO/WARNING (pas DEBUG) pour
        # être visibles dans le journal HA par défaut, sans activer le debug
        # complet. Objectif : pouvoir corréler dans le temps le moment exact
        # où le secteur revient (transition vers "charging"/"full_charged")
        # et tout pulse RESET/PWRBTN, avec un éventuel redémarrage du système.
        if self._last_charger_state is not None and charger_state != self._last_charger_state:
            _LOGGER.info(
                "Kit UPS M1S — changement d'état chargeur : %s -> %s (tension=%d mV)",
                self._last_charger_state,
                charger_state,
                voltage_mv,
            )
        self._last_charger_state = charger_state

        if self._last_is_critical is not None and is_critical != self._last_is_critical:
            _LOGGER.warning(
                "Kit UPS M1S — seuil critique %s (tension=%d mV, seuil=%d mV)",
                "atteint" if is_critical else "quitté",
                voltage_mv,
                self._critical_mv,
            )
        self._last_is_critical = is_critical

        # Log volontairement en WARNING : c'est LE signal recherché pour
        # confirmer que le kit UPS pulse lui-même RESET/PWRBTN (ex: au
        # retour secteur), ce qui expliquerait un redémarrage impromptu du
        # M1S alors qu'il n'a jamais réellement été mis hors tension.
        if reset_state is not None and self._last_reset_state is not None and reset_state != self._last_reset_state:
            _LOGGER.warning(
                "Kit UPS M1S — broche RESET : %s -> %s",
                self._last_reset_state,
                reset_state,
            )
        if reset_state is not None:
            self._last_reset_state = reset_state

        if pwrbtn_state is not None and self._last_pwrbtn_state is not None and pwrbtn_state != self._last_pwrbtn_state:
            _LOGGER.warning(
                "Kit UPS M1S — broche PWRBTN : %s -> %s",
                self._last_pwrbtn_state,
                pwrbtn_state,
            )
        if pwrbtn_state is not None:
            self._last_pwrbtn_state = pwrbtn_state

        if self._battery_logger is not None:
            try:
                await self.hass.async_add_executor_job(
                    self._battery_logger.log,
                    dt_util.now().isoformat(),
                    voltage_mv,
                    charger_state,
                    voltage_mv <= self._low_mv,
                    is_critical,
                    charger_state == CHARGER_STATE_DISCHARGING,
                    reset_state,
                    pwrbtn_state,
                )
            except OSError as err:
                _LOGGER.warning("Écriture du journal batterie impossible: %s", err)

        return M1sUpsData(
            voltage_mv=voltage_mv,
            percentage=percentage,
            is_low=voltage_mv <= self._low_mv,
            is_critical=is_critical,
            charger_state=charger_state,
            is_on_battery=charger_state == CHARGER_STATE_DISCHARGING,
            is_battery_removed=charger_state == CHARGER_STATE_ERROR,
            reset_gpio_state=reset_state,
            pwrbtn_gpio_state=pwrbtn_state,
        )
