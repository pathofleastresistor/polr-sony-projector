"""Switch platform for the Sony Projector integration."""

from dataclasses import dataclass
from typing import Any, Final, override

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import Item
from .coordinator import SonyProjectorConfigEntry, SonyProjectorCoordinator
from .entity import SonyProjectorEntity, SonyProjectorItemEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class SonyProjectorSwitchDescription(SwitchEntityDescription):
    """Describes a setting that is on or off."""

    item: Item


SWITCHES: Final = (
    SonyProjectorSwitchDescription(
        key="picture_muting",
        translation_key="picture_muting",
        item=Item.PICTURE_MUTING,
    ),
    SonyProjectorSwitchDescription(
        key="reality_creation",
        translation_key="reality_creation",
        item=Item.REALITY_CREATION,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
    SonyProjectorSwitchDescription(
        key="input_lag_reduction",
        translation_key="input_lag_reduction",
        item=Item.INPUT_LAG_REDUCTION,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonyProjectorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the projector switches from a config entry."""
    async_add_entities([SonyProjectorSwitch(entry.runtime_data.main)])
    async_add_entities(
        SonyProjectorSettingSwitch(
            entry.runtime_data.main, description.item, description
        )
        for description in SWITCHES
    )


class SonyProjectorSwitch(SonyProjectorEntity[SonyProjectorCoordinator], SwitchEntity):
    """Power switch of a projector."""

    _attr_name = None
    _attr_translation_key = "power"

    def __init__(self, coordinator: SonyProjectorCoordinator) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, "power")

    @property
    @override
    def is_on(self) -> bool | None:
        """Return whether the projector is on."""
        data = self.coordinator.data_or_none
        return data.is_on if data else None

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the projector on."""
        await self.coordinator.async_set_power(True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the projector off."""
        await self.coordinator.async_set_power(False)


class SonyProjectorSettingSwitch(SonyProjectorItemEntity, SwitchEntity):
    """A setting that is on or off."""

    @property
    @override
    def is_on(self) -> bool:
        """Return whether the setting is on."""
        return bool(self._value)

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the setting on."""
        await self._async_set_value(1)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the setting off."""
        await self._async_set_value(0)
