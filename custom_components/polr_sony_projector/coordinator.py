"""Data update coordinator for the Sony Projector integration."""

from datetime import timedelta
import logging
from typing import Final, override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .client import (
    SonyProjectorClient,
    SonyProjectorCommandError,
    SonyProjectorConnectionError,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL: Final = timedelta(seconds=30)
ATTEMPTS: Final = 3

type SonyProjectorConfigEntry = ConfigEntry[SonyProjectorCoordinator]


class SonyProjectorCoordinator(DataUpdateCoordinator[bool]):
    """Poll the power state. The data is True while the projector is on."""

    config_entry: SonyProjectorConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: SonyProjectorConfigEntry,
        client: SonyProjectorClient,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=config_entry.title,
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self.client = client

    @override
    async def _async_update_data(self) -> bool:
        """Fetch the power state."""
        # Ride out a dropped connection rather than flicker to unavailable: an
        # on -> unavailable -> off sequence is missed by on -> off triggers.
        # Before the first success there is no state to protect, so don't hold
        # up Home Assistant's startup.
        attempts = 1 if self.data_or_none is None else ATTEMPTS
        try:
            return await self.client.async_get_power(attempts=attempts)
        except SonyProjectorConnectionError as err:
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        except SonyProjectorCommandError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    async def async_set_power(self, on: bool) -> None:
        """Turn the projector on or off."""
        try:
            await self.client.async_set_power(on, attempts=ATTEMPTS)
        except SonyProjectorConnectionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        except SonyProjectorCommandError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        # The projector accepted the command but needs a moment to report the
        # new state. Show it now; this also pushes the next poll a full interval
        # out, so it can't read the old state and flip the switch back.
        self.async_set_updated_data(on)
