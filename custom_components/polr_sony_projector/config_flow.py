"""Config flow for the Sony Projector integration."""

from collections.abc import Mapping
import logging
from typing import Any, override

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_MODEL, CONF_PASSWORD
from homeassistant.core import DOMAIN as HOMEASSISTANT_DOMAIN
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.util.network import is_host_valid
import probatio

from .adcp import AdcpClient, SonyProjectorAuthError
from .client import (
    ProjectorInfo,
    SonyProjectorClient,
    SonyProjectorCommandError,
    SonyProjectorConnectionError,
    SonyProjectorError,
)
from .const import CONF_SERIAL_NUMBER, DEFAULT_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
HOST_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): TextSelector(),
        probatio.Optional(CONF_PASSWORD): PASSWORD_SELECTOR,
    }
)
REAUTH_SCHEMA = probatio.Schema({probatio.Required(CONF_PASSWORD): PASSWORD_SELECTOR})


def _entry_data(host: str, password: str | None, info: ProjectorInfo) -> dict[str, Any]:
    """Return config entry data. Fixed details are kept for offline startups."""
    return {
        CONF_HOST: host,
        CONF_PASSWORD: password,
        CONF_MODEL: info.model,
        CONF_SERIAL_NUMBER: info.serial_number,
    }


class SonyProjectorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for a Sony projector."""

    VERSION = 1

    async def _async_identify(
        self, host: str, password: str | None
    ) -> tuple[ProjectorInfo | None, dict[str, str]]:
        """Return the projector at a host, or the errors to show."""
        if not is_host_valid(host):
            return None, {CONF_HOST: "invalid_host"}
        try:
            info = await SonyProjectorClient(host).async_get_info()
        except SonyProjectorConnectionError:
            return None, {"base": "cannot_connect"}
        except SonyProjectorCommandError:
            _LOGGER.debug("Could not identify %s", host, exc_info=True)
            return None, {"base": "not_supported"}
        except Exception:
            _LOGGER.exception("Unexpected exception")
            return None, {"base": "unknown"}
        if password and (error := await self._async_check_password(host, password)):
            return None, {CONF_PASSWORD: error}
        return info, {}

    async def _async_check_password(self, host: str, password: str) -> str | None:
        """Return the error to show for a password."""
        try:
            await AdcpClient(host, password).async_check()
        except SonyProjectorAuthError:
            return "invalid_auth"
        except SonyProjectorError:
            _LOGGER.debug("Could not use ADCP on %s", host, exc_info=True)
            return "no_adcp"
        return None

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow started by the user."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            password = user_input.get(CONF_PASSWORD)
            info, errors = await self._async_identify(host, password)
            if info:
                await self.async_set_unique_id(format_mac(info.mac_address))
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(
                    title=info.model or DEFAULT_NAME,
                    data=_entry_data(host, password, info),
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(HOST_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a change of address or password."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            password = user_input.get(CONF_PASSWORD)
            info, errors = await self._async_identify(host, password)
            # The form doesn't show the stored password. Empty means no change.
            password = password or entry.data.get(CONF_PASSWORD)
            if info:
                await self.async_set_unique_id(format_mac(info.mac_address))
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(
                    entry, data_updates=_entry_data(host, password, info)
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                HOST_SCHEMA, user_input or {CONF_HOST: entry.data[CONF_HOST]}
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle a password that no longer works."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            if error := await self._async_check_password(
                entry.data[CONF_HOST], password
            ):
                errors[CONF_PASSWORD] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: password}
                )
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=REAUTH_SCHEMA, errors=errors
        )

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Follow a configured projector to a new IP address."""
        await self.async_set_unique_id(format_mac(discovery_info.macaddress))
        self._abort_if_unique_id_configured(updates={CONF_HOST: discovery_info.ip})
        # The manifest only matches devices that are already set up.
        return self.async_abort(
            reason="no_devices_found", translation_domain=HOMEASSISTANT_DOMAIN
        )
