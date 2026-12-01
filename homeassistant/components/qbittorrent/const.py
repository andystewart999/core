"""Constants for qBittorrent."""

from typing import Final

DOMAIN: Final = "qbittorrent"

DEFAULT_NAME = "qBittorrent"
DEFAULT_URL = "http://127.0.0.1:8080"

STATE_ATTR_TORRENTS = "torrents"
STATE_ATTR_ALL_TORRENTS = "all_torrents"
# TODO: https://docs.github.com/en/pull-requests/how-tos/review-pull-requests/commenting-on-a-pull-request

STATE_UP_DOWN = "up_down"
STATE_SEEDING = "seeding"
STATE_DOWNLOADING = "downloading"

###Constants relating to events
# Configuration settings
CONF_EVENT_COMPLETED = "torrent_complete"
CONF_EVENT_ADDED = "torrent_added"
CONF_EVENT_REMOVED = "torrent_removed"

# Event names
EVENT_COMPLETED = DOMAIN + "_" + CONF_EVENT_COMPLETED
EVENT_ADDED = DOMAIN + "_" + CONF_EVENT_ADDED
EVENT_REMOVED = DOMAIN + "_" + CONF_EVENT_REMOVED

# Event-specific configs
EVENT_MODE_DISABLED = "disabled"
EVENT_MODE_PER_TORRENT = "per_torrent"
EVENT_MODE_COMBINED = "combined"

# Event-specific defaults
DEFAULT_EVENT_COMPLETED = EVENT_MODE_PER_TORRENT
DEFAULT_EVENT_ADDED = EVENT_MODE_DISABLED
DEFAULT_EVENT_REMOVED = EVENT_MODE_DISABLED
