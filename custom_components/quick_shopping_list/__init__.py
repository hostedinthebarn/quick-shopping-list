"""Set up Quick Shopping List."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse

from .conversation_agent import QuickShoppingListConversationAgent
from .const import (
    DEFAULT_STORE,
    DOMAIN,
    ITEM_STATUS_ACTIVE,
    ITEM_STATUS_PURCHASED,
    SERVICE_ADD_ITEM,
    SERVICE_CLEAR_PURCHASED,
    SERVICE_CLASSIFY_UNSORTED,
    SERVICE_LIST_GROUPED,
    SERVICE_LIST_ITEMS,
    SERVICE_DELETE_ITEM,
    SERVICE_MARK_ACTIVE,
    SERVICE_MARK_PURCHASED,
    SERVICE_REFRESH_IMAGES,
    SERVICE_SET_WALK_ORDER,
    SERVICE_SNOOZE_ITEM,
    SERVICE_START_CAPTURE_SESSION,
    SERVICE_STOP_CAPTURE_SESSION,
    SERVICE_UNSNOOZE_ITEM,
    SERVICE_UPDATE_ITEM,
    SNOOZE_HOURS_DEFAULT,
    SNOOZE_HOURS_MAX,
)
from .coordinator import QuickShoppingListManager
from .http import QuickShoppingListImageUploadView
from .images import ImageLibrary
from .panel import async_register_panel, async_unregister_panel
from .storage import ShoppingListStore
from .websocket import async_register_websockets

PLATFORMS: list[str] = ["sensor", "select"]

ADD_ITEM_SCHEMA = vol.Schema(
    {
        vol.Required("name"): str,
        vol.Optional("quantity", default=""): str,
        vol.Optional("notes", default=""): str,
        vol.Optional("source", default="manual"): str,
        vol.Optional("voice_transcript", default=""): str,
        vol.Optional("tags", default=[]): [str],
        vol.Optional("product_id", default=""): str,
        # The pantry sends this so a scanned item gets its exact picture rather
        # than a guess from its name.
        vol.Optional("gtin", default=""): str,
        vol.Optional("store", default=""): str,
        vol.Optional("department", default=""): str,
    }
)

REFRESH_IMAGES_SCHEMA = vol.Schema(
    {vol.Optional("include_purchased", default=False): bool}
)

LIST_GROUPED_SCHEMA = vol.Schema({vol.Optional("store"): str})

CLASSIFY_UNSORTED_SCHEMA = vol.Schema(
    {
        vol.Optional("include_purchased", default=False): bool,
        vol.Optional("dry_run", default=False): bool,
    }
)

LIST_ITEMS_SCHEMA = vol.Schema({vol.Optional("product_id"): str,
                                vol.Optional("status"): str})

UPDATE_ITEM_SCHEMA = vol.Schema(
    {
        vol.Required("item_id"): str,
        vol.Optional("name"): str,
        vol.Optional("quantity"): str,
        vol.Optional("notes"): str,
        vol.Optional("status"): vol.In((ITEM_STATUS_ACTIVE, ITEM_STATUS_PURCHASED)),
        vol.Optional("voice_transcript"): str,
        vol.Optional("tags"): [str],
        vol.Optional("store"): str,
        vol.Optional("department"): str,
    }
)

MARK_ITEM_SCHEMA = vol.Schema({vol.Required("item_id"): str})

SNOOZE_ITEM_SCHEMA = vol.Schema(
    {
        vol.Required("item_id"): str,
        vol.Optional("hours", default=SNOOZE_HOURS_DEFAULT): vol.All(
            vol.Coerce(float), vol.Range(min=0.25, max=SNOOZE_HOURS_MAX)),
    }
)

SET_WALK_ORDER_SCHEMA = vol.Schema(
    {
        vol.Required("store"): str,
        vol.Required("departments"): [str],
    }
)

CAPTURE_SESSION_SCHEMA = vol.Schema(
    {
        vol.Optional("conversation_id"): str,
        vol.Optional("source", default="assist"): str,
        vol.Optional("target_tag"): str,
    }
)

STOP_CAPTURE_SESSION_SCHEMA = vol.Schema(
    {
        vol.Optional("conversation_id"): str,
        vol.Optional("reason", default="stopped"): str,
    }
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a config entry."""
    store = ShoppingListStore(hass)
    await store.async_load()
    manager = QuickShoppingListManager(store)
    images = ImageLibrary(hass)
    await images.async_load()
    manager.images = images
    entry.runtime_data = manager
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {"manager": manager}

    conversation.async_set_agent(
        hass, entry, QuickShoppingListConversationAgent(manager)
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # After the platforms, so the entities exist for the wake-up to refresh.
    manager.async_schedule_snooze_wake()
    await async_register_websockets(hass)
    await async_register_panel(hass, entry)
    if not hass.data[DOMAIN].get("_upload_view_registered"):
        hass.http.register_view(QuickShoppingListImageUploadView())
        hass.data[DOMAIN]["_upload_view_registered"] = True
    _async_register_services(hass, entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    manager = getattr(entry, "runtime_data", None)
    if manager is not None:
        manager.async_shutdown()
    conversation.async_unset_agent(hass, entry)
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    async_unregister_panel(hass)
    return unload_ok


def _async_register_services(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Register integration services."""
    ALL_SERVICES = (
        SERVICE_ADD_ITEM,
        SERVICE_UPDATE_ITEM,
        SERVICE_MARK_PURCHASED,
        SERVICE_MARK_ACTIVE,
        SERVICE_SET_WALK_ORDER,
        SERVICE_LIST_GROUPED,
        SERVICE_CLASSIFY_UNSORTED,
        SERVICE_DELETE_ITEM,
        SERVICE_CLEAR_PURCHASED,
        SERVICE_LIST_ITEMS,
        SERVICE_REFRESH_IMAGES,
        SERVICE_START_CAPTURE_SESSION,
        SERVICE_STOP_CAPTURE_SESSION,
        SERVICE_SNOOZE_ITEM,
        SERVICE_UNSNOOZE_ITEM,
    )

    def _get_manager() -> QuickShoppingListManager:
        entries = hass.config_entries.async_entries(DOMAIN, include_disabled=False)
        if not entries:
            raise ValueError("Quick Shopping List is not configured")
        return entries[0].runtime_data

    async def async_add_item(call: ServiceCall) -> None:
        await _get_manager().async_add_item(
            name=call.data["name"],
            quantity=call.data.get("quantity", ""),
            notes=call.data.get("notes", ""),
            source=call.data.get("source", "manual"),
            voice_transcript=call.data.get("voice_transcript", ""),
            tags=call.data.get("tags", []),
            product_id=call.data.get("product_id", ""),
            gtin=call.data.get("gtin", ""),
            store=call.data.get("store", ""),
            department=call.data.get("department", ""),
        )

    async def async_list_items(call: ServiceCall) -> dict:
        """Return items, optionally filtered. Added for pantry_inventory: it
        needs to find an item by product_id to dedupe and to close the loop, and
        reaching into hass.data for another component's coordinator couples the
        two in memory."""
        manager = _get_manager()
        wanted_product = call.data.get("product_id")
        wanted_status = call.data.get("status")
        items = []
        for record in manager.list_items():
            if wanted_product is not None and record.product_id != wanted_product:
                continue
            if wanted_status is not None and record.status != wanted_status:
                continue
            items.append(record.as_dict())
        return {"items": items}

    async def async_update_item(call: ServiceCall) -> None:
        updates = dict(call.data)
        item_id = updates.pop("item_id")
        await _get_manager().async_update_item(item_id, **updates)

    async def async_mark_purchased(call: ServiceCall) -> None:
        await _get_manager().async_update_item(
            call.data["item_id"], status=ITEM_STATUS_PURCHASED
        )

    async def async_mark_active(call: ServiceCall) -> None:
        await _get_manager().async_update_item(
            call.data["item_id"], status=ITEM_STATUS_ACTIVE
        )

    async def async_delete_item(call: ServiceCall) -> None:
        await _get_manager().async_delete_item(call.data["item_id"])

    async def async_snooze_item(call: ServiceCall) -> None:
        await _get_manager().async_snooze_item(
            call.data["item_id"], hours=call.data.get("hours", SNOOZE_HOURS_DEFAULT))

    async def async_unsnooze_item(call: ServiceCall) -> None:
        await _get_manager().async_unsnooze_item(call.data["item_id"])

    async def async_classify_unsorted(call: ServiceCall) -> dict:
        return await _get_manager().async_classify_unsorted(
            include_purchased=call.data.get("include_purchased", False),
            dry_run=call.data.get("dry_run", False))

    async def async_refresh_images(call: ServiceCall) -> dict:
        return await _get_manager().async_refresh_images(
            include_purchased=call.data.get("include_purchased", False))

    async def async_list_grouped(call: ServiceCall) -> dict:
        """Active items for one store, grouped and in walk order.

        The readout the June design wanted for Assist - "here is your Walmart
        walk: Produce, bananas; Deli, ..." - and the same call the panel makes,
        so the two can never disagree.
        """
        manager = _get_manager()
        store = call.data.get("store") or DEFAULT_STORE
        return {
            "store": store,
            "walk_order": manager.get_walk_order(store),
            "groups": manager.group_active_items(store),
        }

    async def async_set_walk_order(call: ServiceCall) -> dict:
        return {"walk_order": await _get_manager().async_set_walk_order(
            call.data["store"], call.data["departments"])}

    async def async_clear_purchased(call: ServiceCall) -> None:  # noqa: ARG001
        await _get_manager().async_clear_purchased()

    async def async_start_capture_session(call: ServiceCall) -> None:
        await _get_manager().async_start_capture_session(
            conversation_id=call.data.get("conversation_id"),
            source=call.data.get("source", "assist"),
            target_tag=call.data.get("target_tag"),
        )

    async def async_stop_capture_session(call: ServiceCall) -> None:
        await _get_manager().async_stop_capture_session(
            conversation_id=call.data.get("conversation_id"),
            reason=call.data.get("reason", "stopped")
        )

    hass.services.async_register(
        DOMAIN, SERVICE_ADD_ITEM, async_add_item, schema=ADD_ITEM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_UPDATE_ITEM, async_update_item, schema=UPDATE_ITEM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_MARK_PURCHASED, async_mark_purchased, schema=MARK_ITEM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_MARK_ACTIVE, async_mark_active, schema=MARK_ITEM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_ITEM, async_delete_item, schema=MARK_ITEM_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_CLEAR_PURCHASED, async_clear_purchased)
    hass.services.async_register(
        DOMAIN, SERVICE_SNOOZE_ITEM, async_snooze_item, schema=SNOOZE_ITEM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_UNSNOOZE_ITEM, async_unsnooze_item, schema=MARK_ITEM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CLASSIFY_UNSORTED,
        async_classify_unsorted,
        schema=CLASSIFY_UNSORTED_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_LIST_GROUPED,
        async_list_grouped,
        schema=LIST_GROUPED_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_WALK_ORDER,
        async_set_walk_order,
        schema=SET_WALK_ORDER_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REFRESH_IMAGES,
        async_refresh_images,
        schema=REFRESH_IMAGES_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_LIST_ITEMS,
        async_list_items,
        schema=LIST_ITEMS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_START_CAPTURE_SESSION,
        async_start_capture_session,
        schema=CAPTURE_SESSION_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_STOP_CAPTURE_SESSION,
        async_stop_capture_session,
        schema=STOP_CAPTURE_SESSION_SCHEMA,
    )

    def _remove_services() -> None:
        """Must return None.

        This was a lambda wrapping a list comprehension, so it handed HA a list
        of Nones. `_async_process_on_unload` treats any non-None return as a
        coroutine to schedule and raised "a coroutine was expected, got
        [None, None, ...]" - aborting the unload AFTER the services had already
        been removed, which left the integration half-torn-down and every
        service missing until a full restart.
        """
        for svc in ALL_SERVICES:
            hass.services.async_remove(DOMAIN, svc)

    entry.async_on_unload(_remove_services)
