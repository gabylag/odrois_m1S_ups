"""Bouton pour notifier le kit UPS d'un arrêt logiciel imminent."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import M1sUpsCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: M1sUpsCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([M1sUpsNotifyPoweroffButton(coordinator, entry)])


class M1sUpsNotifyPoweroffButton(ButtonEntity):
    """Envoie '@P0#' au kit UPS pour l'informer qu'un arrêt logiciel a lieu.

    À appeler juste avant d'arrêter HAOS (ex: dans une automatisation, avant
    hassio.host_shutdown) pour que le kit passe en sommeil proprement et
    redémarre automatiquement au retour du secteur, plutôt que de subir la
    coupure matérielle forcée sous 3300 mV.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "notify_poweroff"
    _attr_device_class = ButtonDeviceClass.RESTART

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_notify_poweroff"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="ODROID M1S UPS",
            manufacturer="Hardkernel",
            model="M1S-UPS",
            sw_version=coordinator.firmware_version,
        )

    async def async_press(self) -> None:
        await self._coordinator._client.async_notify_poweroff()  # noqa: SLF001
