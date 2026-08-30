"""Config flow pour ODROID M1S UPS."""
from __future__ import annotations

from typing import Any

import serial.tools.list_ports
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    CONF_BAUDRATE,
    CONF_CRITICAL_VOLTAGE_MV,
    CONF_EMPTY_VOLTAGE_MV,
    CONF_FULL_VOLTAGE_MV,
    CONF_LOG_FILE_PATH,
    CONF_LOW_VOLTAGE_MV,
    CONF_SCAN_INTERVAL,
    CONF_SERIAL_PORT,
    DEFAULT_BAUDRATE,
    DEFAULT_CRITICAL_VOLTAGE_MV,
    DEFAULT_EMPTY_VOLTAGE_MV,
    DEFAULT_FULL_VOLTAGE_MV,
    DEFAULT_LOG_FILE_PATH,
    DEFAULT_LOW_VOLTAGE_MV,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .serial_client import M1sUpsClient, M1sUpsSerialError

MANUAL_ENTRY = "manual"


def _list_serial_ports() -> dict[str, str]:
    ports = {p.device: f"{p.device} ({p.description})" for p in serial.tools.list_ports.comports()}
    ports[MANUAL_ENTRY] = "Saisie manuelle du chemin"
    return ports


async def _async_test_connection(port: str, baudrate: int) -> str | None:
    """Teste la connexion. Retourne un code d'erreur, ou None si OK."""
    client = M1sUpsClient(port, baudrate)
    try:
        await client.async_read_voltage_mv()
    except M1sUpsSerialError:
        return "cannot_connect"
    finally:
        await client.async_close()
    return None


class M1sUpsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Gère la configuration initiale de l'intégration."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        ports = await self.hass.async_add_executor_job(_list_serial_ports)

        if user_input is not None:
            port = user_input[CONF_SERIAL_PORT]
            if port == MANUAL_ENTRY:
                return await self.async_step_manual()

            return await self._async_try_connect(port, user_input[CONF_BAUDRATE])

        schema = vol.Schema(
            {
                vol.Required(CONF_SERIAL_PORT, default=next(iter(ports), MANUAL_ENTRY)): vol.In(
                    ports
                ),
                vol.Required(CONF_BAUDRATE, default=DEFAULT_BAUDRATE): int,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            return await self._async_try_connect(
                user_input[CONF_SERIAL_PORT], user_input[CONF_BAUDRATE]
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_SERIAL_PORT, default="/dev/ttyACM0"): str,
                vol.Required(CONF_BAUDRATE, default=DEFAULT_BAUDRATE): int,
            }
        )
        return self.async_show_form(step_id="manual", data_schema=schema, errors=errors)

    async def _async_try_connect(
        self, port: str, baudrate: int
    ) -> config_entries.ConfigFlowResult:
        error = await _async_test_connection(port, baudrate)

        if error:
            schema = vol.Schema(
                {
                    vol.Required(CONF_SERIAL_PORT, default=port): str,
                    vol.Required(CONF_BAUDRATE, default=baudrate): int,
                }
            )
            return self.async_show_form(
                step_id="manual", data_schema=schema, errors={"base": error}
            )

        await self.async_set_unique_id(f"{DOMAIN}_{port}")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title="ODROID M1S UPS",
            data={CONF_SERIAL_PORT: port, CONF_BAUDRATE: baudrate},
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> M1sUpsOptionsFlow:
        return M1sUpsOptionsFlow(config_entry)


class M1sUpsOptionsFlow(config_entries.OptionsFlow):
    """Permet d'ajuster le port série, la vitesse, les seuils et l'intervalle."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry
        self._pending: dict[str, Any] = {}

    def _current(self, key: str, default: Any) -> Any:
        """Valeur actuelle : options si présentes, sinon data, sinon défaut."""
        opts = self._config_entry.options
        data = self._config_entry.data
        return opts.get(key, data.get(key, default))

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        ports = await self.hass.async_add_executor_job(_list_serial_ports)
        current_port = self._current(CONF_SERIAL_PORT, "")

        if user_input is not None:
            self._pending = user_input
            if user_input[CONF_SERIAL_PORT] == MANUAL_ENTRY:
                return await self.async_step_manual_port()
            return await self._async_finish(user_input[CONF_SERIAL_PORT])

        # Si le port actuellement configuré n'est plus détecté (ex: renommé
        # ttyACM0 -> ttyACM1 après reboot), on l'ajoute quand même à la liste
        # pour ne pas forcer un aller-retour par la saisie manuelle.
        if current_port and current_port not in ports:
            ports = {current_port: f"{current_port} (configuré, non détecté actuellement)", **ports}

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SERIAL_PORT,
                    default=current_port if current_port in ports else MANUAL_ENTRY,
                ): vol.In(ports),
                vol.Required(
                    CONF_BAUDRATE, default=self._current(CONF_BAUDRATE, DEFAULT_BAUDRATE)
                ): int,
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=self._current(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): int,
                vol.Required(
                    CONF_EMPTY_VOLTAGE_MV,
                    default=self._current(CONF_EMPTY_VOLTAGE_MV, DEFAULT_EMPTY_VOLTAGE_MV),
                ): int,
                vol.Required(
                    CONF_FULL_VOLTAGE_MV,
                    default=self._current(CONF_FULL_VOLTAGE_MV, DEFAULT_FULL_VOLTAGE_MV),
                ): int,
                vol.Required(
                    CONF_LOW_VOLTAGE_MV,
                    default=self._current(CONF_LOW_VOLTAGE_MV, DEFAULT_LOW_VOLTAGE_MV),
                ): int,
                vol.Required(
                    CONF_CRITICAL_VOLTAGE_MV,
                    default=self._current(
                        CONF_CRITICAL_VOLTAGE_MV, DEFAULT_CRITICAL_VOLTAGE_MV
                    ),
                ): int,
                vol.Optional(
                    CONF_LOG_FILE_PATH,
                    description={
                        "suggested_value": self._current(
                            CONF_LOG_FILE_PATH, DEFAULT_LOG_FILE_PATH
                        )
                    },
                ): str,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

    async def async_step_manual_port(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            return await self._async_finish(user_input[CONF_SERIAL_PORT])

        schema = vol.Schema(
            {vol.Required(CONF_SERIAL_PORT, default="/dev/ttyACM0"): str}
        )
        return self.async_show_form(
            step_id="manual_port", data_schema=schema, errors=errors
        )

    async def _async_finish(self, port: str) -> config_entries.ConfigFlowResult:
        baudrate = self._pending[CONF_BAUDRATE]
        error = await _async_test_connection(port, baudrate)

        if error:
            schema = vol.Schema(
                {
                    vol.Required(CONF_SERIAL_PORT, default="/dev/ttyACM0"): str,
                }
            )
            return self.async_show_form(
                step_id="manual_port", data_schema=schema, errors={"base": error}
            )

        result = {**self._pending, CONF_SERIAL_PORT: port}
        return self.async_create_entry(title="", data=result)
