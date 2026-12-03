"""Select entities for Quick Shopping List items."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, STORE_OPTIONS
from .coordinator import QuickShoppingListManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up shopping list item store selectors."""
    manager: QuickShoppingListManager = hass.data[DOMAIN][entry.entry_id]["manager"]
    manager.add_select_entities = async_add_entities

    entities: list[SelectEntity] = []
    for item in manager.list_items():
        entity = QuickShoppingListItemStoreSelect(manager, item.item_id)
        manager.item_select_entities[item.item_id] = entity
        entities.append(entity)

    async_add_entities(entities)


class QuickShoppingListItemStoreSelect(SelectEntity):
    """Represent one shopping item store selector."""

    _attr_has_entity_name = True
    _attr_options = list(STORE_OPTIONS)

    def __init__(self, manager: QuickShoppingListManager, item_id: str) -> None:
        """Initialize the select entity."""
        self.manager = manager
        self.item_id = item_id

    @property
    def unique_id(self) -> str:
        """Return the unique ID."""
        return f"{DOMAIN}_{self.item_id}_store"

    @property
    def available(self) -> bool:
        """Return whether the entity is still backed by an item."""
        return self.manager.get_item(self.item_id) is not None

    @property
    def name(self) -> str:
        """Return the entity name."""
        item = self.manager.get_item(self.item_id)
        if item is None:
            return self.item_id
        quantity = item.quantity.strip()
        if quantity:
            return f"{quantity} - {item.name}"
        return item.name

    @property
    def icon(self) -> str:
        """Return the entity icon."""
        return self.manager.get_item_icon(self.item_id)

    @property
    def current_option(self) -> str | None:
        """Return the current selected option."""
        return self.manager.get_item_store(self.item_id)

    @property
    def extra_state_attributes(self) -> dict:
        """Return extra attributes."""
        item = self.manager.get_item(self.item_id)
        if item is None:
            return {}
        return {
            "item_id": item.item_id,
            "status": item.status,
            "quantity": item.quantity,
            "item_name": item.name,
            "tags": item.tags,
            "store": item.store,
            "department": item.department,
        }

    async def async_select_option(self, option: str) -> None:
        """Update the item's store.

        Writes the field; async_update_item mirrors it into tags[0] while the
        dual-write window is open. Previously this replaced the whole tag list,
        which is what made any second tag unsafe to add.
        """
        await self.manager.async_update_item(self.item_id, store=option)
