"""Sensor platform for the Sony Projector integration."""

from typing import Final, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import Item
from .coordinator import SonyProjectorConfigEntry
from .entity import (
    SonyProjectorItemEntity,
    SonyProjectorSignalEntity,
    async_add_signal_entities,
)

PARALLEL_UPDATES = 0

LAMP_HOURS: Final = SensorEntityDescription(
    key="lamp_hours",
    translation_key="lamp_hours",
    device_class=SensorDeviceClass.DURATION,
    native_unit_of_measurement=UnitOfTime.HOURS,
    # Goes back to zero with a new lamp.
    state_class=SensorStateClass.TOTAL_INCREASING,
    entity_category=EntityCategory.DIAGNOSTIC,
)

SIGNAL_FORMAT: Final = SensorEntityDescription(
    key="signal_format",
    translation_key="signal_format",
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonyProjectorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the projector sensors from a config entry."""
    async_add_entities(
        [SonyProjectorSensor(entry.runtime_data.main, Item.LAMP_HOURS, LAMP_HOURS)]
    )
    signal = entry.runtime_data.signal
    async_add_signal_entities(
        signal,
        async_add_entities,
        lambda: [SonyProjectorSignalFormat(signal, SIGNAL_FORMAT)],
    )


class SonyProjectorSensor(SonyProjectorItemEntity, SensorEntity):
    """A number the projector reports."""

    @property
    @override
    def native_value(self) -> int | None:
        """Return the number."""
        return self._value


class SonyProjectorSignalFormat(SonyProjectorSignalEntity, SensorEntity):
    """The format of the incoming signal."""

    @property
    @override
    def native_value(self) -> str | None:
        """Return the format, or None without a signal."""
        return self.coordinator.data.format
