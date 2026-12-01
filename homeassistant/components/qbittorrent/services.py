"""Services for the qBittorrent integration."""

import logging
from enum import StrEnum
from typing import Any

import probatio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import config_validation as cv

from .const import STATE_ATTR_ALL_TORRENTS, STATE_ATTR_TORRENTS

# Temporary shim before 2026.12 is released
try:
    from homeassistant.const import CommonServiceArgument
except ImportError:
    from enum import StrEnum

    class CommonServiceArgument(StrEnum):
        CONFIG_ENTRY_ID = "config_entry_id"
        DEVICE_ID = "device_id"
        ENTITY_ID = "entity_id"


from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .coordinator import QBittorrentConfigEntry, QBittorrentDataCoordinator
from .helpers import format_torrents

_LOGGER = logging.getLogger(__name__)


class QBittorrentService(StrEnum):
    """Store keys for qBittorrent services."""

    DELETE_TORRENTS = "delete_torrents"
    GET_TORRENTS = "get_torrents"
    GET_ALL_TORRENTS = "get_all_torrents"
    START_TORRENTS = "start_torrents"
    STOP_TORRENTS = "stop_torrents"


class QBittorrentServiceArgument(StrEnum):
    """Store keys for qBittorrent service arguments."""

    TORRENT_FILTER = "torrent_filter"
    TORRENT_HASHES = "torrent_hashes"
    DELETE_FILES = "delete_files"


# Defining a service schema as part of service registration means that we
# don't have to spend so much time checking for missing fields and setting
# appropriate defaults

SERVICE_SCHEMA = probatio.Schema(
    {
        probatio.Optional("device_id", default=None): probatio.Any(None, cv.string),
        probatio.Optional(
            QBittorrentServiceArgument.TORRENT_FILTER, default="all"
        ): probatio.In(
            [
                "all",
                "active",
                "inactive",
                "paused",
                "seeding",
                "started",
                "errored",
            ]
        ),
        probatio.Optional(
            QBittorrentServiceArgument.TORRENT_HASHES, default=None
        ): probatio.Any(None, cv.string),
        probatio.Optional(
            QBittorrentServiceArgument.DELETE_FILES, default=False
        ): cv.boolean,
    }
)

# Intentionally using the string value 'none' for hashes so an empty value doesn't translate to ALL torrents
SERVICE_SCHEMA_DELETE_TORRENTS = probatio.Schema(
    {
        probatio.Optional("device_id", default=None): probatio.Any(None, cv.string),
        probatio.Optional(
            QBittorrentServiceArgument.TORRENT_FILTER, default="all"
        ): cv.string,
        probatio.Required(
            QBittorrentServiceArgument.TORRENT_HASHES, default="None"
        ): cv.string,
        probatio.Optional(
            QBittorrentServiceArgument.DELETE_FILES, default=False
        ): cv.boolean,
    }
)


async def _handle_get_torrents(
    service_call: ServiceCall, new_format: bool = False
) -> dict[str, Any] | None:
    """Get all or a subset of torrents from all connected services or one connected service."""

    hass = service_call.hass
    torrents = {}

    if service_call.data[CommonServiceArgument.DEVICE_ID] is None:
        # Iterate through all connected services
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            coordinator: QBittorrentDataCoordinator = entry.runtime_data
            items = await coordinator.get_torrents(
                service_call.data[QBittorrentServiceArgument.TORRENT_FILTER],
                service_call.data[QBittorrentServiceArgument.TORRENT_HASHES],
            )

            torrents[entry.entry_id] = format_torrents(items)

        if new_format:
            # Simpler, consistent format for the new services
            # Existing services' compatibility is maintained
            return torrents
        else:
            return {STATE_ATTR_ALL_TORRENTS: torrents}
    else:
        # Only use the specified service
        device_registry = dr.async_get(hass)
        device_entry = device_registry.async_get(
            service_call.data[CommonServiceArgument.DEVICE_ID]
        )

        if device_entry is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_device",
                translation_placeholders={
                    "device_id": service_call.data[CommonServiceArgument.DEVICE_ID]
                },
            )

        entry_id = None

        for key, value in device_entry.identifiers:
            if key == DOMAIN:
                entry_id = value
                break
        else:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_entry_id",
                translation_placeholders={"device_id": entry_id or ""},
            )

        entry: QBittorrentConfigEntry | None = hass.config_entries.async_get_entry(
            entry_id
        )
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_entry_id",
                translation_placeholders={"device_id": entry_id},
            )
        coordinator = entry.runtime_data
        items = await coordinator.get_torrents(
            service_call.data[QBittorrentServiceArgument.TORRENT_FILTER],
            service_call.data[QBittorrentServiceArgument.TORRENT_HASHES],
        )

        if new_format:
            # Simpler, consistent format for the new services
            # Existing services' compatibility is maintained
            torrents[entry.entry_id] = format_torrents(items)
            return torrents
        else:
            torrents = format_torrents(items)
            return {STATE_ATTR_TORRENTS: torrents}


async def _handle_get_all_torrents(service_call: ServiceCall) -> dict[str, Any] | None:
    """Get all or a subset of torrents from all connected services or one connected service.
    Leverage _get_torrents for the list, this function and service is just here
    for backwards compatibilty."""

    return await _handle_get_torrents(service_call)


async def _handle_delete_torrents(service_call: ServiceCall) -> dict[str, Any] | None:
    """Get all or a subset of torrents from all connected services or one connected service.
    Leverage _get_torrents for the list, then just go through and call delete_torrents as required."""

    torrents = await _handle_get_torrents(service_call, new_format=True)

    # Iterate through the list, connect to the correct coordinator(s) and call 'delete_torrents'
    hass = service_call.hass

    _LOGGER.error(f"torrents = {torrents}")
    for entry_id, entry_torrents in torrents.values():
        _LOGGER.error(f"entry_id = {entry_id}, entry_torrents = {entry_torrents}")
        entry: QBittorrentConfigEntry = hass.config_entries.async_get_entry(entry_id)
        coordinator = entry.runtime_data
        await coordinator.delete_torrents(
            entry_torrents, service_call.data[QBittorrentServiceArgument.DELETE_FILES]
        )

    # Not strictly necessary to return anything - delete_torrents can't return anything, so we can't report on success or failure
    return torrents


async def _handle_start_torrents(service_call: ServiceCall) -> dict[str, Any] | None:
    """Get all or a subset of torrents from all connected services or one connected service.
    Leverage _get_torrents for the list, then just go through and call start_torrents as required."""

    torrents = await _handle_get_torrents(service_call, new_format=True)

    # Iterate through the list, connect to the correct coordinator(s) and call 'start_torrents'
    hass = service_call.hass

    _LOGGER.error(f"torrents = {torrents}")
    for entry_id, entry_torrents in torrents.items():
        _LOGGER.error(f"entry_id = {entry_id}")
        entry: QBittorrentConfigEntry = hass.config_entries.async_get_entry(entry_id)
        coordinator = entry.runtime_data

        torrent_hashes = [
            entry_torrent["id"] for entry_torrent in entry_torrents.values()
        ]

        _LOGGER.error(f"torrent_hashes = {torrent_hashes}")
        await coordinator.start_torrents(torrent_hashes)

    # Not strictly necessary to return anything - start_torrents can't return anything, so we can't report on success or failure
    return torrents


async def _handle_stop_torrents(service_call: ServiceCall) -> dict[str, Any] | None:
    """Get all or a subset of torrents from all connected services or one connected service.
    Leverage _get_torrents for the list, then just go through and call stop_torrents as required."""

    torrents = await _handle_get_torrents(service_call, new_format=True)

    # Iterate through the list, connect to the correct coordinator(s) and call 'stop_torrents'
    hass = service_call.hass

    _LOGGER.error(f"torrents = {torrents}")
    for entry_id, entry_torrents in torrents.items():
        _LOGGER.error(f"entry_id = {entry_id}")
        entry: QBittorrentConfigEntry = hass.config_entries.async_get_entry(entry_id)
        coordinator = entry.runtime_data

        torrent_hashes = [
            entry_torrent["id"] for entry_torrent in entry_torrents.values()
        ]

        _LOGGER.error(f"torrent_hashes = {torrent_hashes}")
        await coordinator.stop_torrents(torrent_hashes)

    # Not strictly necessary to return anything - stop_torrents can't return anything, so we can't report on success or failure
    return torrents


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Set up the services for the qBittorrent integration."""

    hass.services.async_register(
        domain=DOMAIN,
        service=QBittorrentService.DELETE_TORRENTS,
        service_func=_handle_delete_torrents,
        schema=SERVICE_SCHEMA_DELETE_TORRENTS,
        supports_response=SupportsResponse.ONLY,
    )

    hass.services.async_register(
        domain=DOMAIN,
        service=QBittorrentService.GET_TORRENTS,
        service_func=_handle_get_torrents,
        schema=SERVICE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )

    hass.services.async_register(
        domain=DOMAIN,
        service=QBittorrentService.GET_ALL_TORRENTS,
        service_func=_handle_get_all_torrents,
        schema=SERVICE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )

    hass.services.async_register(
        domain=DOMAIN,
        service=QBittorrentService.START_TORRENTS,
        service_func=_handle_start_torrents,
        schema=SERVICE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )

    hass.services.async_register(
        domain=DOMAIN,
        service=QBittorrentService.STOP_TORRENTS,
        service_func=_handle_stop_torrents,
        schema=SERVICE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
