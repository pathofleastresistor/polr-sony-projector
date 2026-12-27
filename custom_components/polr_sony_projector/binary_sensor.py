"""Binary sensor platform for the Sony Projector integration."""

from typing import Any, Final, override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import Item
from .const import VIDEO_SIGNAL_KEY
from .coordinator import SonyProjectorConfigEntry
from .entity import (
    SonyProjectorItemEntity,
    SonyProjectorSignalEntity,
    async_add_signal_entities,
)

PARALLEL_UPDATES = 0

# The status is a set of flags: several can be raised at once.
PROBLEMS: Final = {
    0x01: "lamp",
    0x02: "fan",
    0x04: "cover",
    0x08: "temperature",
    0x10: "5v_power",
    0x20: "power",
    0x40: "temperature_warning",
}

PROBLEM: Final = BinarySensorEntityDescription(
    key="problem",
    device_class=BinarySensorDeviceClass.PROBLEM,
    entity_category=EntityCategory.DIAGNOSTIC,
)

VIDEO_SIGNAL: Final = BinarySensorEntityDescription(
    key=VIDEO_SIGNAL_KEY,
    translation_key="video_signal",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
)

SIGNAL_WARNING: Final = BinarySensorEntityDescription(
    key="signal_warning",
    translation_key="signal_warning",
    device_class=BinarySensorDeviceClass.PROBLEM,
    entity_category=EntityCategory.DIAGNOSTIC,
    entity_registry_enabled_default=False,
)
_NO_WARNING: Final = "no_warn"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonyProjectorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the projector binary sensors from a config entry."""
    async_add_entities(
        [SonyProjectorProblem(entry.runtime_data.main, Item.STATUS_ERROR, PROBLEM)]
    )
    signal = entry.runtime_data.signal
    async_add_signal_entities(
        signal,
        async_add_entities,
        lambda: [
            SonyProjectorVideoSignal(signal, VIDEO_SIGNAL),
            SonyProjectorSignalWarning(signal, SIGNAL_WARNING, "warning"),
        ],
    )


class SonyProjectorProblem(SonyProjectorItemEntity, BinarySensorEntity):
    """Whether the projector reports an error."""

    @property
    @override
    def is_on(self) -> bool:
        """Return whether there is an error."""
        return bool(self._value)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what the errors are about."""
        value = self._value or 0
        return {"problems": [name for flag, name in PROBLEMS.items() if value & flag]}


class SonyProjectorVideoSignal(SonyProjectorSignalEntity, BinarySensorEntity):
    """Whether the projector receives a usable signal on the selected input."""

    @property
    @override
    def is_on(self) -> bool:
        """Return whether there is a signal."""
        return self.coordinator.data.format is not None


class SonyProjectorSignalWarning(SonyProjectorSignalEntity, BinarySensorEntity):
    """Whether the projector warns, such as about an unsupported signal."""

    @property
    def _warnings(self) -> list[str]:
        if not isinstance(self._value, list):
            return []
        warnings = [str(warning)[:40] for warning in self._value[:20]]
        return [warning for warning in warnings if warning != _NO_WARNING]

    @property
    @override
    def is_on(self) -> bool:
        """Return whether there is a warning."""
        return bool(self._warnings)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the warnings as the projector names them."""
        return {"warnings": self._warnings}
