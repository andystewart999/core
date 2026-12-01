"""The QBittorrent coordinator."""

import logging
from collections.abc import Iterable
from datetime import timedelta
from typing import override

from qbittorrentapi import (
    APIConnectionError,
    Client,
    Forbidden403Error,
    LoginFailed,
    SyncMainDataDictionary,
    TorrentInfoList,
)
from qbittorrentapi.torrents import TorrentStatusesT

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    CONF_EVENT_ADDED,
    CONF_EVENT_COMPLETED,
    CONF_EVENT_REMOVED,
    DEFAULT_EVENT_ADDED,
    DEFAULT_EVENT_COMPLETED,
    DEFAULT_EVENT_REMOVED,
    DOMAIN,
    EVENT_ADDED,
    EVENT_COMPLETED,
    EVENT_MODE_COMBINED,
    EVENT_MODE_PER_TORRENT,
    EVENT_REMOVED,
)

_LOGGER = logging.getLogger(__name__)

type QBittorrentConfigEntry = ConfigEntry[QBittorrentDataCoordinator]


class QBittorrentDataCoordinator(DataUpdateCoordinator[SyncMainDataDictionary]):
    """Coordinator for updating QBittorrent data."""

    config_entry: QBittorrentConfigEntry

    def __init__(
        self, hass: HomeAssistant, config_entry: QBittorrentConfigEntry, client: Client
    ) -> None:
        """Initialize coordinator."""
        self.client = client
        self.config_entry = config_entry
        self._is_alternative_mode_enabled = False

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=30),
        )

    @override
    async def _async_update_data(self) -> SyncMainDataDictionary:
        previous_data = self.data

        try:
            new_data, speed_limits_mode = await self.hass.async_add_executor_job(
                self._fetch_data
            )
        except (LoginFailed, Forbidden403Error) as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="login_error"
            ) from exc
        except APIConnectionError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from exc
        self._is_alternative_mode_enabled = speed_limits_mode == "1"

        if new_data is not None and previous_data is not None:
            # Raise events if/as required
            await self._raise_events(previous_data.torrents, new_data.torrents)

        return new_data

    def _fetch_data(self) -> tuple[SyncMainDataDictionary, str]:
        """Fetch the main data and the speed limits mode."""
        return (
            self.client.sync_maindata(),
            self.client.transfer_speed_limits_mode(),
        )

    def set_alt_speed_enabled(self, is_enabled: bool) -> None:
        """Set the alternative speed mode."""
        self.client.transfer_toggle_speed_limits_mode(is_enabled)

    def toggle_alt_speed_enabled(self) -> None:
        """Toggle the alternative speed mode."""
        self.client.transfer_toggle_speed_limits_mode()

    def get_alt_speed_enabled(self) -> bool:
        """Get the alternative speed mode."""
        return self._is_alternative_mode_enabled

    async def delete_torrents(
        self,
        torrent_hashes: str | Iterable[str] | None = None,
        delete_files: bool = False,
    ) -> None:
        """Async method to delete one or more qBittorrent torrents."""
        try:
            await self.hass.async_add_executor_job(
                lambda: self.client.torrents.delete(
                    torrent_hashes=torrent_hashes,
                    delete_files=delete_files,
                )
            )
        except (LoginFailed, Forbidden403Error) as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="login_error"
            ) from exc
        except APIConnectionError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from exc

    async def get_torrents(
        self,
        torrent_filter: TorrentStatusesT,
        torrent_hashes: str | Iterable[str] | None = None,
    ) -> TorrentInfoList:
        """Async method to get qBittorrent torrents."""
        try:
            torrents = await self.hass.async_add_executor_job(
                lambda: self.client.torrents_info(
                    status_filter=torrent_filter,
                    torrent_hashes=torrent_hashes,
                )
            )
        except (LoginFailed, Forbidden403Error) as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="login_error"
            ) from exc
        except APIConnectionError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from exc

        return torrents

    async def start_torrents(
        self, torrent_hashes: str | Iterable[str] | None = None
    ) -> None:
        """Async method to start one or more qBittorrent torrents."""
        try:
            await self.hass.async_add_executor_job(
                lambda: self.client.torrents.start(
                    torrent_hashes=torrent_hashes,
                )
            )
        except (LoginFailed, Forbidden403Error) as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="login_error"
            ) from exc
        except APIConnectionError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from exc

    async def stop_torrents(
        self, torrent_hashes: str | Iterable[str] | None = None
    ) -> None:
        """Async method to stop one or more qBittorrent torrents."""
        try:
            await self.hass.async_add_executor_job(
                lambda: self.client.torrents.stop(
                    torrent_hashes=torrent_hashes,
                )
            )
        except (LoginFailed, Forbidden403Error) as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="login_error"
            ) from exc
        except APIConnectionError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from exc

    async def _raise_events(self, previous_torrents, new_torrents):
        """Review current torrent info and determine if any events should be raised"""

        # Only attempt this if the coordinator is connected and we actually have to based on the options
        if self.last_update_success:
            completed_event_option = self.config_entry.options.get(
                CONF_EVENT_COMPLETED, DEFAULT_EVENT_COMPLETED
            )
            added_event_option = self.config_entry.options.get(
                CONF_EVENT_ADDED, DEFAULT_EVENT_ADDED
            )
            removed_event_option = self.config_entry.options.get(
                CONF_EVENT_REMOVED, DEFAULT_EVENT_REMOVED
            )

            # The Pythonic check
            valid_options = (EVENT_MODE_PER_TORRENT, EVENT_MODE_COMBINED)
            if any(
                option in options
                for options in (
                    completed_event_option,
                    added_event_option,
                    removed_event_option,
                )
                for option in valid_options
            ):
                (
                    completed_torrents,
                    added_torrents,
                    removed_torrents,
                ) = await self._compare_torrents(previous_torrents, new_torrents)

                # Has anything changed that we care about?  Raise events as required
                # We need to include entry_id so raised actions know which integration to be handed off to, if there are multiple integration config entries
                event_changes = [
                    (completed_torrents, EVENT_COMPLETED, completed_event_option),
                    (added_torrents, EVENT_ADDED, added_event_option),
                    (removed_torrents, EVENT_REMOVED, removed_event_option),
                ]

                for torrent_group, event_type, event_value in event_changes:
                    # Fire the event(s) if there are torrents in any of the three categories
                    if not torrent_group:
                        continue

                    if event_value == EVENT_MODE_PER_TORRENT:
                        for torrent in torrent_group:
                            event_data = {
                                "entry_id": self.config_entry.entry_id,
                                "torrent": [torrent],
                            }
                            self.hass.bus.async_fire(event_type, event_data)
                    else:
                        event_data = {
                            "entry_id": self.config_entry.entry_id,
                            "torrent": torrent_group,
                        }
                        self.hass.bus.async_fire(event_type, event_data)

    async def _compare_torrents(
        self, previous_torrents, new_torrents
    ):  # TODO - define the parameters and the output for typing
        # Return three lists containing all changed torrents and their new state

        completed_torrents = []
        added_torrents = []
        removed_torrents = []

        for torrent in previous_torrents:
            # See if each torrent is still in the just-retrieved list
            # If not, it's been deleted since the last poll
            # If it's still there, check the completed_date value - has it just finished?
            prev_id = torrent
            prev_completed_date = previous_torrents[prev_id].get("completed", None)

            found_torrent = next(
                (torrent for torrent in new_torrents if torrent == prev_id),
                None,
            )
            if found_torrent is not None:
                # Still there compared to last time - but has it just finished downloading?
                if (
                    new_torrents[found_torrent].get("completed_date", None) is not None
                    and new_torrents[found_torrent].get("completed_date", None)
                    != prev_completed_date
                ):
                    # It's just finished downloading
                    completed_torrents.append(found_torrent)
            else:
                # It's been removed since the last poll
                removed_torrents.append(torrent)

        for torrent in new_torrents:
            # See if any new torrents have been added - it won't be in previous_torrents
            new_id = torrent
            new_torrent = next(
                (torrent for torrent in previous_torrents if torrent == new_id),
                None,
            )
            if new_torrent is None:
                # It wasn't found in previous_torrents so it's just been added
                added_torrents.append(torrent)

        return completed_torrents, added_torrents, removed_torrents
