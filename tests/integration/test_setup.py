"""The integration loads, works and unloads inside real Home Assistant core."""
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.setup import async_setup_component
from custom_components.quick_shopping_list.images import ImageLibrary
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "quick_shopping_list"


async def test_add_list_and_unload(hass, hass_storage):
    assert await async_setup_component(hass, "homeassistant", {})
    entry = MockConfigEntry(domain=DOMAIN, data={"admin_only": False})
    entry.add_to_hass(hass)
    # No network: the picture lookup is the only thing here that would use it.
    with patch.object(ImageLibrary, "async_autofill", return_value=None):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        await hass.services.async_call(
            DOMAIN, "add_item", {"name": "milk", "store": "Costco"}, blocking=True)
        result = await hass.services.async_call(
            DOMAIN, "list_grouped", {"store": "Costco"}, blocking=True, return_response=True)
        assert [g["department"] for g in result["groups"]] == ["dairy_eggs"]
        assert hass_storage[f"{DOMAIN}.storage"]["data"]["items"][0]["name"] == "milk"

        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert not hass.services.has_service(DOMAIN, "add_item")
