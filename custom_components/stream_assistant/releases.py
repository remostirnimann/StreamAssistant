"""Whether the bridge release that fits this integration exists on GitHub.

The bridge downloads {release}/SHA256SUMS.txt first when it updates itself, so that file
existing means the update can work. A test or development build of the integration can
carry a version without a release; then no update is offered instead of one that fails.
"""

from __future__ import annotations

import logging
import time

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

RELEASE_FILE_URL = "https://github.com/remostirnimann/StreamAssistant/releases/download/v{version}/SHA256SUMS.txt"
# A missing or unreachable release is looked up again after this many seconds
RECHECK_SECONDS = 3600
FETCH_TIMEOUT = 15

DATA_RELEASES: HassKey[ReleaseCheck] = HassKey(f"{DOMAIN}_releases")


class ReleaseCheck:
    """Remembers which releases exist; a release found once stays found."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize."""
        self.hass = hass
        self._found: set[str] = set()
        self._checked: dict[str, float] = {}

    def exists(self, version: str) -> bool:
        """True once the release was found."""
        return version in self._found

    async def async_check(self, version: str) -> bool:
        """Look the release up (at most once per RECHECK_SECONDS while it is missing)."""
        if version in self._found:
            return True
        last = self._checked.get(version)
        if last is not None and time.monotonic() - last < RECHECK_SECONDS:
            return False
        self._checked[version] = time.monotonic()
        if await self._async_fetch(version):
            self._found.add(version)
            return True
        return False

    async def _async_fetch(self, version: str) -> bool:
        url = RELEASE_FILE_URL.format(version=version)
        try:
            async with async_get_clientsession(self.hass).head(
                url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=FETCH_TIMEOUT)
            ) as response:
                if response.status == 200:
                    return True
                _LOGGER.debug("No bridge release %s yet (HTTP %s)", version, response.status)
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("Could not look up bridge release %s: %s", version, err)
        return False


def release_check(hass: HomeAssistant) -> ReleaseCheck:
    """The integration's release check."""
    if (check := hass.data.get(DATA_RELEASES)) is None:
        check = hass.data[DATA_RELEASES] = ReleaseCheck(hass)
    return check
