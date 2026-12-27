"""Tests for the config flow."""

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.polr_sony_projector.const import DOMAIN

from .conftest import HOST, UNIQUE_ID
from .fake_projector import FakeProjector


async def _user(hass: HomeAssistant, host: str):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={CONF_HOST: host}
    )


async def test_user(hass: HomeAssistant, projector: FakeProjector) -> None:
    """A user can add a projector, once."""
    result = await _user(hass, HOST)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "VPL-VW295ES"
    assert result["result"].unique_id == UNIQUE_ID

    result = await _user(hass, HOST)
    assert result["reason"] == "already_configured"


async def test_user_errors(hass: HomeAssistant, projector: FakeProjector) -> None:
    """Errors are shown and can be recovered from."""
    result = await _user(hass, "not a host")
    assert result["errors"] == {CONF_HOST: "invalid_host"}

    projector.reject = True
    assert (await _user(hass, HOST))["errors"] == {"base": "not_supported"}
    projector.reject = False

    await projector.stop()
    result = await _user(hass, HOST)
    assert result["errors"] == {"base": "cannot_connect"}

    await projector.start()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("mac", "reason", "host"),
    [
        ("0200000000aa", "reconfigure_successful", HOST),
        ("0200000000bb", "wrong_device", "192.0.2.1"),
    ],
)
async def test_reconfigure(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    mac: str,
    reason: str,
    host: str,
) -> None:
    """The address can change, but not to another projector."""
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_HOST: "192.0.2.1"}
    )
    projector.items[0x9000] = bytes.fromhex(mac)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST}
    )
    assert result["reason"] == reason
    assert entry.data[CONF_HOST] == host
    await hass.async_block_till_done()


async def test_dhcp_updates_address(
    hass: HomeAssistant, projector: FakeProjector, entry: MockConfigEntry
) -> None:
    """A new IP address is picked up."""
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_HOST: "192.0.2.1"}
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(ip=HOST, hostname="", macaddress="0200000000aa"),
    )
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST
    await hass.async_block_till_done()


async def test_dhcp_ignores_unknown_devices(hass: HomeAssistant) -> None:
    """Discovery only follows projectors that are already set up."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(ip=HOST, hostname="", macaddress="0200000000ff"),
    )
    assert result["reason"] == "no_devices_found"


@pytest.mark.parametrize(
    ("item", "answer", "error"),
    [
        (0x9000, bytes(6), "not_supported"),
        (0x8001, None, "unknown"),
    ],
)
async def test_user_unusable_answers(
    hass: HomeAssistant,
    projector: FakeProjector,
    item: int,
    answer: bytes | None,
    error: str,
) -> None:
    """Odd answers end in an error, not a crash."""
    if answer is not None:
        projector.items[item] = answer
        result = await _user(hass, HOST)
    else:
        with patch(
            "custom_components.polr_sony_projector.config_flow"
            ".SonyProjectorClient.async_get_info",
            side_effect=RuntimeError,
        ):
            result = await _user(hass, HOST)
    assert result["errors"] == {"base": error}
