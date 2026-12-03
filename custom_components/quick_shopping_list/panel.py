"""Support for Quick Shopping List custom panel."""

from __future__ import annotations

import os
from functools import partial

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    DOMAIN,
    IMAGES_DIR_NAME,
    IMAGES_STATIC_PATH,
    PANEL_API_PATH,
    PANEL_API_URL,
    PANEL_ICON,
    PANEL_NAME,
    PANEL_TITLE,
    PANEL_URL,
)


async def async_register_panel(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Register the custom panel."""
    static_path = os.path.join(os.path.dirname(__file__), "panel", "dist")
    # Item pictures. Served from .storage rather than from the component
    # directory: a component directory is replaced wholesale on an upgrade, and
    # losing every photo to a version bump would be an unpleasant surprise.
    # aiohttp refuses to register a static route on a directory that does not
    # exist, so create it first - this runs before the library loads.
    images_path = hass.config.path(".storage", IMAGES_DIR_NAME)
    await hass.async_add_executor_job(
        partial(os.makedirs, images_path, exist_ok=True))
    registered_key = f"{DOMAIN}_static_path_registered"

    if not hass.data.setdefault(registered_key, False):
        await hass.http.async_register_static_paths([
            StaticPathConfig(PANEL_API_PATH, static_path, cache_headers=True),
            # Filenames are random and never reused, so caching hard is safe:
            # a changed picture is a different URL.
            StaticPathConfig(IMAGES_STATIC_PATH, images_path, cache_headers=True),
        ])
        hass.data[registered_key] = True

    admin_only = entry.options.get("admin_only", entry.data.get("admin_only", True))
    sidebar_title = entry.options.get(
        "sidebar_title", entry.data.get("sidebar_title", PANEL_TITLE)
    )

    await panel_custom.async_register_panel(
        hass,
        webcomponent_name=PANEL_NAME,
        frontend_url_path=PANEL_URL,
        module_url=PANEL_API_URL,
        sidebar_title=sidebar_title,
        sidebar_icon=PANEL_ICON,
        require_admin=admin_only,
        config={},
    )


def async_unregister_panel(hass: HomeAssistant) -> None:
    """Unregister the custom panel."""
    frontend.async_remove_panel(hass, PANEL_URL)
