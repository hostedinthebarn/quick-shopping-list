"""Sensors for Quick Shopping List items."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import QuickShoppingListManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up shopping list item sensors."""
    manager: QuickShoppingListManager = hass.data[DOMAIN][entry.entry_id]["manager"]
    manager.add_sensor_entities = async_add_entities

    entities: list[SensorEntity] = [QuickShoppingListCaptureSessionSensor(manager)]
    for item in manager.list_items():
        entity = QuickShoppingListItemSensor(manager, item.item_id)
        manager.item_sensor_entities[item.item_id] = entity
        entities.append(entity)

    async_add_entities(entities)


class QuickShoppingListItemSensor(SensorEntity):
    """Represent one shopping list item."""

    _attr_has_entity_name = True

    def __init__(self, manager: QuickShoppingListManager, item_id: str) -> None:
        """Initialize the item entity."""
        self.manager = manager
        self.item_id = item_id

    @property
    def unique_id(self) -> str:
        """Return the unique ID."""
        return f"{DOMAIN}_{self.item_id}"

    @property
    def available(self) -> bool:
        """Return whether the entity is still backed by an item."""
        return self.manager.get_item(self.item_id) is not None

    @property
    def name(self) -> str:
        """Return the entity name."""
        item = self.manager.get_item(self.item_id)
        return item.name if item else self.item_id

    @property
    def native_value(self) -> str | None:
        """Return the entity state."""
        return self.manager.get_item_state(self.item_id)["state"]

    @property
    def icon(self) -> str:
        """Return the entity icon."""
        return self.manager.get_item_icon(self.item_id)

    @property
    def extra_state_attributes(self) -> dict:
        """Return extra attributes."""
        return self.manager.get_item_state(self.item_id)["attributes"]


class QuickShoppingListCaptureSessionSensor(SensorEntity):
    """Represent shopping-list Assist capture mode."""

    _attr_has_entity_name = True

    def __init__(self, manager: QuickShoppingListManager) -> None:
        """Initialize the session sensor."""
        self.manager = manager
        self.manager.capture_session_entity = self

    @property
    def unique_id(self) -> str:
        """Return the unique ID."""
        return f"{DOMAIN}_capture_session"

    @property
    def name(self) -> str:
        """Return the entity name."""
        return "Shopping List Capture Session"

    @property
    def native_value(self) -> str:
        """Return the entity state."""
        return self.manager.get_capture_session_state()["state"]

    @property
    def icon(self) -> str:
        """Return the entity icon."""
        state = self.manager.get_capture_session_state()["state"]
        return (
            "mdi:comment-processing"
            if state == "active"
            else "mdi:comment-processing-outline"
        )

    @property
    def extra_state_attributes(self) -> dict:
        """Return extra attributes."""
        return self.manager.get_capture_session_state()["attributes"]
