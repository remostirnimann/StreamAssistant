"""The bridge update is only offered for releases that exist on GitHub."""

from __future__ import annotations

import aiohttp
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.stream_assistant import releases
from custom_components.stream_assistant.bridge_hub import BridgeHub
from custom_components.stream_assistant.releases import RELEASE_FILE_URL, release_check

from .common import SetupEntry, bridge_entry, entity_id, wait_for
from .fake_bridge import BRIDGE_ID, FakeBridge


async def test_release_lookup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.undo()  # the real lookup, against the mocked GitHub
    aioclient_mock.head(RELEASE_FILE_URL.format(version="1.0.0"), status=200)
    aioclient_mock.head(RELEASE_FILE_URL.format(version="1.0.1"), status=404)
    aioclient_mock.head(RELEASE_FILE_URL.format(version="1.0.2"), exc=aiohttp.ClientError("offline"))
    check = release_check(hass)
    assert release_check(hass) is check

    assert await check.async_check("1.0.0") and check.exists("1.0.0")
    assert not await check.async_check("1.0.1") and not check.exists("1.0.1")
    assert not await check.async_check("1.0.2")
    calls = aioclient_mock.call_count
    # Found stays found, missing is not asked again within the hour
    assert await check.async_check("1.0.0")
    assert not await check.async_check("1.0.1")
    assert aioclient_mock.call_count == calls
    monkeypatch.setattr(releases, "RECHECK_SECONDS", 0)
    assert not await check.async_check("1.0.1")
    assert aioclient_mock.call_count == calls + 1


async def test_no_offer_without_a_release(
    hass: HomeAssistant,
    setup_entry: SetupEntry,
    fake_bridge: FakeBridge,
    monkeypatch: pytest.MonkeyPatch,
    release_published: list[str],
) -> None:
    published = False

    async def fetch(self: releases.ReleaseCheck, version: str) -> bool:
        release_published.append(version)
        return published

    monkeypatch.setattr(releases.ReleaseCheck, "_async_fetch", fetch)
    monkeypatch.setattr(releases, "RECHECK_SECONDS", 0)
    monkeypatch.setattr("custom_components.stream_assistant.bridge_hub.VERSION", "9.9.9")
    entry = await setup_entry(bridge_entry(fake_bridge))
    hub: BridgeHub = entry.runtime_data
    await wait_for(lambda: hub.connected and release_published)
    await hass.async_block_till_done()
    update = entity_id(hass, "update", f"bridge-{BRIDGE_ID}_update")
    state = hass.states.get(update)
    # Not published: the bridge's own version, nothing to install
    assert hub.latest_version is None and not hub.needs_update
    assert state.state == "off" and state.attributes["latest_version"] == hub.bridge_version

    # Published later: offered at the next connect
    published = True
    await fake_bridge.drop()
    await wait_for(lambda: hub.latest_version == "9.9.9")
    await hass.async_block_till_done()
    assert hass.states.get(update).attributes["latest_version"] == "9.9.9"
    assert hub.needs_update
