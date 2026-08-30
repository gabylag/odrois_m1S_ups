"""Binary sensors pour ODROID M1S UPS."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import M1sUpsCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: M1sUpsCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            M1sUpsLowBatterySensor(coordinator, entry),
            M1sUpsCriticalBatterySensor(coordinator, entry),
            M1sUpsOnBatterySensor(coordinator, entry),
            M1sUpsBatteryRemovedSensor(coordinator, entry),
        ]
    )


class M1sUpsBaseBinarySensor(CoordinatorEntity[M1sUpsCoordinator], BinarySensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="ODROID M1S UPS",
            manufacturer="Hardkernel",
            model="M1S-UPS",
            sw_version=coordinator.firmware_version,
        )


class M1sUpsLowBatterySensor(M1sUpsBaseBinarySensor):
    """S'active sous le seuil 'low' configuré (par défaut 3550 mV)."""

    _attr_translation_key = "battery_low"
    _attr_device_class = BinarySensorDeviceClass.BATTERY

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_battery_low"

    @property
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.is_low


class M1sUpsCriticalBatterySensor(M1sUpsBaseBinarySensor):
    """S'active sous le seuil 'critique' — à utiliser pour déclencher l'arrêt de HAOS.

    Par défaut réglé un peu au-dessus de la coupure matérielle forcée du kit
    (confirmée à 3300 mV dans le PDF Hardkernel), pour laisser à Home
    Assistant le temps de s'arrêter proprement avant que le kit ne coupe
    l'alimentation de force.
    """

    _attr_translation_key = "battery_critical"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_battery_critical"

    @property
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.is_critical


class M1sUpsOnBatterySensor(M1sUpsBaseBinarySensor):
    """Actif quand le secteur est coupé et que l'alimentation vient de la batterie.

    Basé sur l'état chargeur "discharging" renvoyé par la requête "@C0#".
    """

    _attr_translation_key = "on_battery"
    _attr_device_class = BinarySensorDeviceClass.POWER

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_on_battery"

    @property
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.is_on_battery


class M1sUpsBatteryRemovedSensor(M1sUpsBaseBinarySensor):
    """Actif quand le kit UPS signale une batterie absente/débranchée."""

    _attr_translation_key = "battery_removed"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = None

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_battery_removed"

    @property
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.is_battery_removed
