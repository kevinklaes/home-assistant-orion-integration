"""The Orion Sleep integration (Orion's official API, personal API keys)."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import migration, parsing
from .api import OrionApiClient
from .const import (
    API_KEYS_URL,
    CONF_API_KEY,
    CONF_PARTNER_API_KEY,
    CONF_PARTNER_AUTH_METHOD,
    CONF_PARTNER_KEY_REQUIRED,
    DOMAIN,
    ISSUE_PARTNER_KEY_INVALID,
    ISSUE_PARTNER_KEY_REQUIRED,
)
from .coordinator import OrionDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_VERSION = 2
CONFIG_MINOR_VERSION = 1


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate a 1.x entry (OTP tokens or API key) to version 2. No network."""
    if entry.version > CONFIG_VERSION:
        # Written by a newer release; a downgrade needs the entry re-added.
        _LOGGER.error(
            "Orion Sleep entry version %s is newer than this release supports",
            entry.version,
        )
        return False

    if entry.version == 1:
        data, options = migration.migrate_v1(dict(entry.data), dict(entry.options))
        unique_id = migration.migrate_v1_unique_id(entry.unique_id, entry.data)
        hass.config_entries.async_update_entry(
            entry,
            data=data,
            options=options,
            unique_id=unique_id,
            version=CONFIG_VERSION,
            minor_version=CONFIG_MINOR_VERSION,
        )
        _LOGGER.info(
            "Migrated Orion Sleep entry to version %s.%s%s",
            CONFIG_VERSION,
            CONFIG_MINOR_VERSION,
            "" if data.get(CONF_API_KEY) else "; an API key is needed (reauth)",
        )
    return True


def _partner_key_required(entry: ConfigEntry) -> bool:
    """A partner is configured (or was, by code) but has no API key."""
    if entry.data.get(CONF_PARTNER_API_KEY):
        return False
    return bool(
        entry.data.get(CONF_PARTNER_KEY_REQUIRED)
        or entry.data.get(CONF_PARTNER_AUTH_METHOD)
    )


def _key_snapshot(entry: ConfigEntry) -> tuple:
    """Entry data whose change must reload the entry (besides options)."""
    return (
        entry.data.get(CONF_PARTNER_API_KEY),
        _partner_key_required(entry),
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Orion Sleep from a config entry."""
    api_key = entry.data.get(CONF_API_KEY)
    if not api_key:
        # A migrated OTP entry: the official API needs a key, so ask for one.
        raise ConfigEntryAuthFailed("Orion's official API needs an API key")

    session = async_get_clientsession(hass)
    api_client = OrionApiClient(session, api_key)

    partner_client: OrionApiClient | None = None
    partner_api_key = entry.data.get(CONF_PARTNER_API_KEY)
    if partner_api_key:
        partner_client = OrionApiClient(session, partner_api_key)
    else:
        # No partner key: an old "partner key rejected" issue no longer applies.
        ir.async_delete_issue(
            hass, DOMAIN, f"{ISSUE_PARTNER_KEY_INVALID}_{entry.entry_id}"
        )

    required_issue_id = f"{ISSUE_PARTNER_KEY_REQUIRED}_{entry.entry_id}"
    if _partner_key_required(entry):
        ir.async_create_issue(
            hass,
            DOMAIN,
            required_issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_PARTNER_KEY_REQUIRED,
            translation_placeholders={"api_keys_url": API_KEYS_URL},
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, required_issue_id)

    coordinator = OrionDataUpdateCoordinator(hass, entry, api_client, partner_client)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    # Before the platforms: a retired entity's id may be reused in another
    # domain (LED Brightness moves from sensor to number).
    _async_remove_retired_entities(hass, entry, coordinator)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    setup_snapshot = _key_snapshot(entry)

    async def _async_entry_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Reload when options or the partner key change.

        Data-only updates that do not change what setup builds (the
        coordinator setting the entry's ``unique_id``) are ignored; reauth
        reloads by itself.
        """
        if (
            entry.options == coordinator.options
            and _key_snapshot(entry) == setup_snapshot
        ):
            return
        await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_async_entry_updated))

    return True


def _async_remove_retired_entities(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: OrionDataUpdateCoordinator
) -> None:
    """Delete registry entries of entities 2.0.0 no longer creates (REQ-025)."""
    retired: set[tuple[str, str]] = set()
    for device in coordinator.devices:
        device_id = device.get("id")
        if not isinstance(device_id, str) or not device_id:
            continue
        retired |= migration.retired_unique_ids(
            device_id,
            parsing.zone_user_ids(device).keys(),
            coordinator.live_paths(device_id),
        )
    if not retired:
        return

    registry = er.async_get(hass)
    for registry_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (registry_entry.domain, registry_entry.unique_id) in retired:
            _LOGGER.debug("Removing retired entity %s", registry_entry.entity_id)
            registry.async_remove(registry_entry.entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
