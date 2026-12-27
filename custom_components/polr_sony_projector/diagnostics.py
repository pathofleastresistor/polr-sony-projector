"""Diagnostics for the Sony Projector integration."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .const import CONF_SERIAL_NUMBER
from .coordinator import SonyProjectorConfigEntry

TO_REDACT = {CONF_HOST, CONF_PASSWORD, CONF_SERIAL_NUMBER}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SonyProjectorConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data.main
    signal = entry.runtime_data.signal
    data = coordinator.data_or_none
    return {
        "entry_data": async_redact_data(entry.data, TO_REDACT),
        "power": data.power if data else None,
        "values": {item.name.lower(): value for item, value in data.values.items()}
        if data
        else {},
        "last_update_success": coordinator.last_update_success,
        "last_error": type(coordinator.last_exception).__name__
        if coordinator.last_exception
        else None,
        "signal": asdict(signal.data) if signal.data_or_none else None,
        "signal_error": type(signal.last_exception).__name__
        if signal.last_exception
        else None,
    }
