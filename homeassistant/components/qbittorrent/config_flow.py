"""Config flow for qBittorrent."""

import logging
from typing import Any, override

import probatio
from qbittorrentapi import APIConnectionError, Forbidden403Error, LoginFailed

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PASSWORD, CONF_URL, CONF_USERNAME, CONF_VERIFY_SSL
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import selector

from .const import (
    CONF_EVENT_ADDED,
    CONF_EVENT_COMPLETED,
    CONF_EVENT_REMOVED,
    DEFAULT_EVENT_ADDED,
    DEFAULT_EVENT_COMPLETED,
    DEFAULT_EVENT_REMOVED,
    DEFAULT_NAME,
    DEFAULT_URL,
    DOMAIN,
    EVENT_MODE_COMBINED,
    EVENT_MODE_DISABLED,
    EVENT_MODE_PER_TORRENT,
)
from .helpers import setup_client

_LOGGER = logging.getLogger(__name__)

# Define the selector for per-event options
EVENT_MODE_SELECTOR = selector(
    {
        "select": {
            "options": [
                EVENT_MODE_DISABLED,
                EVENT_MODE_PER_TORRENT,
                EVENT_MODE_COMBINED,
            ],
            "mode": "dropdown",
            "multiple": False,
            "translation_key": "torrent_event_selector",
        }
    }
)

# Define the events-related schema that will be shown in its own section
EVENTS_SCHEMA = probatio.Schema(
    {
        probatio.Required(
            CONF_EVENT_ADDED, default=DEFAULT_EVENT_ADDED
        ): EVENT_MODE_SELECTOR,
        probatio.Required(
            CONF_EVENT_COMPLETED, default=DEFAULT_EVENT_COMPLETED
        ): EVENT_MODE_SELECTOR,
        probatio.Required(
            CONF_EVENT_REMOVED, default=DEFAULT_EVENT_REMOVED
        ): EVENT_MODE_SELECTOR,
    }
)

# Define the overall config flow schema
USER_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_URL, default=DEFAULT_URL): str,
        probatio.Required(CONF_USERNAME): str,
        probatio.Required(probatio.Secret(CONF_PASSWORD)): str,
        probatio.Optional(CONF_VERIFY_SSL, default=False): bool,
        probatio.Optional("events"): section(
            EVENTS_SCHEMA,
            {"collapsed": True},
        ),
    }
)

# Define the overall options flow schema
OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Optional("events"): section(
            EVENTS_SCHEMA,
            {"collapsed": False},
        ),
    }
)


class QbittorrentConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow for the qBittorrent integration."""

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> QbittorrentOptionsFlow:
        """Create the options flow."""
        return QbittorrentOptionsFlow()

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a user-initiated config flow."""
        errors = {}

        if user_input is not None:
            self._async_abort_entries_match({CONF_URL: user_input[CONF_URL]})
            try:
                await self.hass.async_add_executor_job(
                    setup_client,
                    user_input[CONF_URL],
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD],
                    user_input[CONF_VERIFY_SSL],
                )
            except (LoginFailed, Forbidden403Error):
                errors = {"base": "invalid_auth"}
            except APIConnectionError:
                errors = {"base": "cannot_connect"}
            else:
                return self.async_create_entry(title=DEFAULT_NAME, data=user_input)

        schema = self.add_suggested_values_to_schema(USER_DATA_SCHEMA, user_input)
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)


class QbittorrentOptionsFlow(OptionsFlowWithReload):
    """Options flow for the qBittorrent integration."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
