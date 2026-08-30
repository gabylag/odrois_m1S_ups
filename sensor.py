"""Capteurs pour ODROID M1S UPS."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfElectricPotential
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CHARGER_STATE_CHARGING,
    CHARGER_STATE_DISCHARGING,
    CHARGER_STATE_ERROR,
    CHARGER_STATE_FULL,
    DOMAIN,
    GPIO_STATE_HIGH,
    GPIO_STATE_LOW,
)
from .coordinator import M1sUpsCoordinator

CHARGER_STATES = [
    CHARGER_STATE_ERROR,
    CHARGER_STATE_CHARGING,
    CHARGER_STATE_FULL,
    CHARGER_STATE_DISCHARGING,
]

GPIO_STATES = [GPIO_STATE_HIGH, GPIO_STATE_LOW]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: M1sUpsCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            M1sUpsVoltageSensor(coordinator, entry),
            M1sUpsPercentageSensor(coordinator, entry),
            M1sUpsChargerStateSensor(coordinator, entry),
            M1sUpsResetGpioSensor(coordinator, entry),
            M1sUpsPwrbtnGpioSensor(coordinator, entry),
        ]
    )


class M1sUpsBaseSensor(CoordinatorEntity[M1sUpsCoordinator], SensorEntity):
    """Base commune pour les capteurs du kit UPS."""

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


class M1sUpsVoltageSensor(M1sUpsBaseSensor):
    """Tension batterie brute en volts."""

    _attr_translation_key = "battery_voltage"
    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_suggested_display_precision = 2
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_voltage"

    @property
    def native_value(self) -> float | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.voltage_mv / 1000


class M1sUpsPercentageSensor(M1sUpsBaseSensor):
    """Pourcentage de batterie estimé (interpolation linéaire des seuils configurés)."""

    _attr_translation_key = "battery_percentage"
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_percentage"

    @property
    def native_value(self) -> float | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.percentage


class M1sUpsChargerStateSensor(M1sUpsBaseSensor):
    """État du chargeur : en charge / charge complète / décharge / batterie retirée.

    Basé sur la requête série "@C0#", confirmée par le PDF Hardkernel.
    "discharging" signifie que le secteur est coupé et que l'appareil
    tourne sur batterie.
    """

    _attr_translation_key = "charger_state"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = CHARGER_STATES

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_charger_state"

    @property
    def native_value(self) -> str | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.charger_state


class M1sUpsResetGpioSensor(M1sUpsBaseSensor):
    """État brut (high/low) de la broche RESET du connecteur de contrôle.

    Lecture seule (commande '*', documentée comme fonction DEBUG dans le
    protocole Hardkernel) — sert au diagnostic des redémarrages inattendus
    du M1S : un changement d'état ici, visible dans les logs de
    l'intégration, indique que le kit UPS pilote lui-même cette broche.
    La polarité (high = actif ou inactif) n'est pas confirmée par la
    documentation publique ; ce capteur expose l'état brut plutôt que
    d'en déduire un statut "problème".
    """

    _attr_translation_key = "reset_gpio_state"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = GPIO_STATES
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_reset_gpio_state"

    @property
    def native_value(self) -> str | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.reset_gpio_state


class M1sUpsPwrbtnGpioSensor(M1sUpsBaseSensor):
    """État brut (high/low) de la broche PWRBTN du connecteur de contrôle.

    Mêmes remarques que pour le capteur RESET ci-dessus.
    """

    _attr_translation_key = "pwrbtn_gpio_state"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = GPIO_STATES
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: M1sUpsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_pwrbtn_gpio_state"

    @property
    def native_value(self) -> str | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.pwrbtn_gpio_state
