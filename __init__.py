"""Intégration ODROID M1S UPS."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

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
from .coordinator import M1sUpsCoordinator
from .serial_client import M1sUpsClient

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Initialise l'intégration à partir d'une config entry."""
    data = entry.data
    options = entry.options

    # Port et vitesse : les options (modifiables depuis "Configurer" sans
    # recréer l'intégration) priment sur les valeurs saisies à la création.
    client = M1sUpsClient(
        port=options.get(CONF_SERIAL_PORT, data[CONF_SERIAL_PORT]),
        baudrate=options.get(CONF_BAUDRATE, data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE)),
    )

    coordinator = M1sUpsCoordinator(
        hass,
        client,
        scan_interval=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        empty_mv=options.get(CONF_EMPTY_VOLTAGE_MV, DEFAULT_EMPTY_VOLTAGE_MV),
        full_mv=options.get(CONF_FULL_VOLTAGE_MV, DEFAULT_FULL_VOLTAGE_MV),
        low_mv=options.get(CONF_LOW_VOLTAGE_MV, DEFAULT_LOW_VOLTAGE_MV),
        critical_mv=options.get(CONF_CRITICAL_VOLTAGE_MV, DEFAULT_CRITICAL_VOLTAGE_MV),
        log_file_path=options.get(CONF_LOG_FILE_PATH, DEFAULT_LOG_FILE_PATH),
    )
    await coordinator.async_setup_battery_log()
    await coordinator.async_config_entry_first_refresh()
    await coordinator.async_fetch_firmware_version()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Recharge l'entrée quand les options changent."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Décharge une config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: M1sUpsCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_close_battery_log()
        await coordinator._client.async_close()  # noqa: SLF001
    return unload_ok
