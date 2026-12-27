"""Remote platform for the Sony Projector integration."""

import asyncio
from collections.abc import Iterable
from typing import Any, Final, override

from homeassistant.components.remote import (
    ATTR_DELAY_SECS,
    ATTR_NUM_REPEATS,
    DEFAULT_DELAY_SECS,
    DEFAULT_NUM_REPEATS,
    RemoteEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import SonyProjectorConfigEntry, SonyProjectorCoordinator
from .entity import SonyProjectorEntity

PARALLEL_UPDATES = 1

KEYS: Final = {
    "menu": 0x1729,
    "up": 0x1735,
    "down": 0x1736,
    "left": 0x1734,
    "right": 0x1733,
    "enter": 0x175A,
    "reset": 0x177B,
    "input": 0x1757,
    "picture_muting": 0x1724,
    "aspect_ratio": 0x196E,
    "picture_preset": 0x195B,
    "motionflow": 0x1705,
    "contrast_up": 0x1718,
    "contrast_down": 0x1719,
    "brightness_up": 0x171E,
    "brightness_down": 0x171F,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonyProjectorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the projector remote from a config entry."""
    async_add_entities([SonyProjectorRemote(entry.runtime_data.main)])


class SonyProjectorRemote(SonyProjectorEntity[SonyProjectorCoordinator], RemoteEntity):
    """The projector's remote control."""

    _attr_translation_key = "remote"

    def __init__(self, coordinator: SonyProjectorCoordinator) -> None:
        """Initialize the remote."""
        super().__init__(coordinator, "remote")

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

    @override
    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        """Press keys one after another."""
        keys = list(command)
        for key in keys:
            if key not in KEYS:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_key",
                    translation_placeholders={"key": key, "keys": ", ".join(KEYS)},
                )
        delay = kwargs.get(ATTR_DELAY_SECS, DEFAULT_DELAY_SECS)
        presses = keys * kwargs.get(ATTR_NUM_REPEATS, DEFAULT_NUM_REPEATS)
        for index, key in enumerate(presses):
            if index:
                await asyncio.sleep(delay)
            await self.coordinator.async_press_key(KEYS[key])
