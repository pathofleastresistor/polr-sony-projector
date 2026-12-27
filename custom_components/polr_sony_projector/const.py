"""Constants for the Sony Projector integration."""

from typing import Final

DOMAIN: Final = "polr_sony_projector"

DEFAULT_NAME: Final = "Sony Projector"
MANUFACTURER: Final = "Sony"

CONF_SERIAL_NUMBER: Final = "serial_number"

# Its presence in the entity registry means that ADCP has worked before.
VIDEO_SIGNAL_KEY: Final = "video_signal"
