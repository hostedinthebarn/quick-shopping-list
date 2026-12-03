"""Websocket commands for Quick Shopping List."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.components.websocket_api import connection, messages
from homeassistant.core import HomeAssistant

from .const import DOMAIN, ITEM_STATUSES, SNOOZE_HOURS_DEFAULT, SNOOZE_HOURS_MAX
from .coordinator import QuickShoppingListManager


def _get_manager(hass: HomeAssistant) -> QuickShoppingListManager:
    entries = hass.config_entries.async_entries(DOMAIN, include_disabled=False)
    if not entries:
        raise ValueError("Quick Shopping List is not configured")
    return entries[0].runtime_data


def websocket_get_dashboard(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return dashboard payload."""
    conn.send_result(msg["id"], _get_manager(hass).get_dashboard_payload())


@websocket_api.async_response
async def websocket_add_item(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Add an item."""
    manager = _get_manager(hass)
    try:
        item = await manager.async_add_item(
            name=msg["name"],
            quantity=msg.get("quantity", ""),
            notes=msg.get("notes", ""),
            source=msg.get("source", "manual"),
            voice_transcript=msg.get("voice_transcript", ""),
            tags=msg.get("tags", []),
            gtin=msg.get("gtin", ""),
            store=msg.get("store", ""),
            department=msg.get("department", ""),
        )
    except ValueError as err:
        # A refused department must say WHY. HA's REST service endpoint
        # flattens every handler exception to an opaque 500, so the websocket
        # is the only path where the reason survives.
        conn.send_error(msg["id"], "add_item_failed", str(err))
        return
    conn.send_result(msg["id"], {"success": True, "item": item.as_dict()})


@websocket_api.async_response
async def websocket_update_item(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Update an item."""
    manager = _get_manager(hass)
    updates = {
        key: msg[key]
        for key in ("name", "quantity", "notes", "status", "voice_transcript",
                    "tags", "store", "department")
        if key in msg
    }
    try:
        item = await manager.async_update_item(msg["item_id"], **updates)
    except ValueError as err:
        conn.send_error(msg["id"], "update_item_failed", str(err))
        return
    conn.send_result(msg["id"], {"success": True, "item": item.as_dict()})


@websocket_api.async_response
async def websocket_snooze_item(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Hide an active item for a while."""
    try:
        item = await _get_manager(hass).async_snooze_item(
            msg["item_id"], hours=msg.get("hours", SNOOZE_HOURS_DEFAULT))
    except ValueError as err:
        conn.send_error(msg["id"], "snooze_item_failed", str(err))
        return
    conn.send_result(msg["id"], {"success": True, "item": item.as_dict()})


@websocket_api.async_response
async def websocket_unsnooze_item(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Put a snoozed item back on the list now."""
    try:
        item = await _get_manager(hass).async_unsnooze_item(msg["item_id"])
    except ValueError as err:
        conn.send_error(msg["id"], "unsnooze_item_failed", str(err))
        return
    conn.send_result(msg["id"], {"success": True, "item": item.as_dict()})


@websocket_api.async_response
async def websocket_set_walk_order(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Replace one store's walk order."""
    try:
        order = await _get_manager(hass).async_set_walk_order(
            msg["store"], msg.get("departments", []))
    except ValueError as err:
        conn.send_error(msg["id"], "set_walk_order_failed", str(err))
        return
    conn.send_result(msg["id"], {"success": True, "walk_order": order})


@websocket_api.async_response
async def websocket_clear_purchased(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Clear purchased items."""
    count = await _get_manager(hass).async_clear_purchased()
    conn.send_result(msg["id"], {"success": True, "cleared": count})


@websocket_api.async_response
async def websocket_delete_item(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Delete one item."""
    manager = _get_manager(hass)
    try:
        await manager.async_delete_item(msg["item_id"])
    except ValueError as err:
        conn.send_error(msg["id"], "delete_item_failed", str(err))
        return
    conn.send_result(msg["id"], {"success": True})


def _images(hass: HomeAssistant):
    """The picture library, or a refusal that says why."""
    manager = _get_manager(hass)
    if manager.images is None:
        raise ValueError("The picture library is not ready yet.")
    return manager, manager.images


@websocket_api.async_response
async def websocket_image_candidates(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Pictures Open Food Facts offers for one item.

    Always a live lookup rather than a cached list: this is only ever called
    when a person has opened the picker and is waiting to choose, and a stale
    set of candidates would be worse than the second it costs.
    """
    try:
        manager, images = _images(hass)
        item = manager.get_item(msg["item_id"])
        if item is None:
            raise ValueError(f"Unknown item_id: {msg['item_id']}")
        candidates = await images.async_candidates(
            msg.get("query") or item.name, item.gtin)
    except ValueError as err:
        conn.send_error(msg["id"], "image_candidates_failed", str(err))
        return
    conn.send_result(msg["id"], {"success": True, "candidates": candidates})


@websocket_api.async_response
async def websocket_set_image(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Keep one of the offered pictures for this item's identity."""
    try:
        manager, images = _images(hass)
        item = manager.get_item(msg["item_id"])
        if item is None:
            raise ValueError(f"Unknown item_id: {msg['item_id']}")
        key = images.key_for(item.name, item.gtin)
        record = await images.async_set_from_url(
            key, msg["image_url"], label=msg.get("label", ""))
        if record is None:
            raise ValueError("That picture could not be downloaded.")
    except ValueError as err:
        conn.send_error(msg["id"], "set_image_failed", str(err))
        return
    await manager.async_refresh()
    conn.send_result(msg["id"], {
        "success": True,
        "image_url": images.url_for(item.name, item.gtin),
    })


@websocket_api.async_response
async def websocket_clear_image(
    hass: HomeAssistant, conn: connection.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Drop this item's picture, and the memory of having looked."""
    try:
        manager, images = _images(hass)
        item = manager.get_item(msg["item_id"])
        if item is None:
            raise ValueError(f"Unknown item_id: {msg['item_id']}")
        await images.async_clear(images.key_for(item.name, item.gtin))
    except ValueError as err:
        conn.send_error(msg["id"], "clear_image_failed", str(err))
        return
    await manager.async_refresh()
    conn.send_result(msg["id"], {"success": True})


async def async_register_websockets(hass: HomeAssistant) -> None:
    """Register websocket commands."""
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/get_dashboard",
        websocket_get_dashboard,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {vol.Required("type"): "quick_shopping_list/get_dashboard"}
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/add_item",
        websocket_add_item,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {
                vol.Required("type"): "quick_shopping_list/add_item",
                vol.Required("name"): str,
                vol.Optional("quantity", default=""): str,
                vol.Optional("notes", default=""): str,
                vol.Optional("source", default="manual"): str,
                vol.Optional("voice_transcript", default=""): str,
                vol.Optional("tags", default=[]): [str],
                # Phase A added these to the HANDLERS but not here. The command
                # schema is PREVENT_EXTRA, so the keys would have been rejected
                # before the handler ever saw them - the support was unreachable
                # from the panel. Unnoticed only because the panel sends tags.
                vol.Optional("store", default=""): str,
                vol.Optional("department", default=""): str,
                vol.Optional("gtin", default=""): str,
            }
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/update_item",
        websocket_update_item,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {
                vol.Required("type"): "quick_shopping_list/update_item",
                vol.Required("item_id"): str,
                vol.Optional("name"): str,
                vol.Optional("quantity"): str,
                vol.Optional("notes"): str,
                vol.Optional("status"): vol.In(ITEM_STATUSES),
                vol.Optional("voice_transcript"): str,
                vol.Optional("tags"): [str],
                vol.Optional("store"): str,
                vol.Optional("department"): str,
            }
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/snooze_item",
        websocket_snooze_item,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {
                vol.Required("type"): "quick_shopping_list/snooze_item",
                vol.Required("item_id"): str,
                vol.Optional("hours", default=SNOOZE_HOURS_DEFAULT): vol.All(
                    vol.Coerce(float), vol.Range(min=0.25, max=SNOOZE_HOURS_MAX)),
            }
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/unsnooze_item",
        websocket_unsnooze_item,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {
                vol.Required("type"): "quick_shopping_list/unsnooze_item",
                vol.Required("item_id"): str,
            }
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/set_walk_order",
        websocket_set_walk_order,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {
                vol.Required("type"): "quick_shopping_list/set_walk_order",
                vol.Required("store"): str,
                vol.Required("departments"): [str],
            }
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/clear_purchased",
        websocket_clear_purchased,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {vol.Required("type"): "quick_shopping_list/clear_purchased"}
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/image_candidates",
        websocket_image_candidates,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {
                vol.Required("type"): "quick_shopping_list/image_candidates",
                vol.Required("item_id"): str,
                vol.Optional("query"): str,
            }
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/set_image",
        websocket_set_image,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {
                vol.Required("type"): "quick_shopping_list/set_image",
                vol.Required("item_id"): str,
                vol.Required("image_url"): str,
                vol.Optional("label", default=""): str,
            }
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/clear_image",
        websocket_clear_image,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {
                vol.Required("type"): "quick_shopping_list/clear_image",
                vol.Required("item_id"): str,
            }
        ),
    )
    websocket_api.async_register_command(
        hass,
        "quick_shopping_list/delete_item",
        websocket_delete_item,
        messages.BASE_COMMAND_MESSAGE_SCHEMA.extend(
            {
                vol.Required("type"): "quick_shopping_list/delete_item",
                vol.Required("item_id"): str,
            }
        ),
    )
