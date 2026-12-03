"""Photo upload endpoint.

A websocket command would have to carry the photo as base64 inside a JSON
message - a third larger, and against the same message-size ceiling every
other command shares. An HTTP view takes the bytes as they are.

The body is the raw image, not a multipart form: the panel already holds a
`File` object from the camera input and can hand it straight to `fetch` as
the body, which removes the encoder on one side and the parser on the other.
"""

from __future__ import annotations

import logging

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN, UPLOAD_MAX_BYTES, UPLOAD_URL

_LOGGER = logging.getLogger(__name__)


class QuickShoppingListImageUploadView(HomeAssistantView):
    """POST a photo for one shopping list item."""

    url = UPLOAD_URL
    name = "api:quick_shopping_list:image"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Store the posted image against the item's identity key."""
        hass: HomeAssistant = request.app["hass"]
        item_id = request.query.get("item_id", "")
        if not item_id:
            return self.json_message("item_id is required", 400)

        entries = hass.config_entries.async_entries(DOMAIN, include_disabled=False)
        if not entries:
            return self.json_message("Quick Shopping List is not configured", 503)
        manager = entries[0].runtime_data
        item = manager.get_item(item_id)
        if item is None:
            return self.json_message(f"Unknown item_id: {item_id}", 404)
        if manager.images is None:
            return self.json_message("Image library is not ready", 503)

        # Read one byte past the cap so an oversized body is refused rather
        # than silently truncated into a corrupt JPEG.
        data = await request.content.read(UPLOAD_MAX_BYTES + 1)
        if not data:
            return self.json_message("Empty upload", 400)
        if len(data) > UPLOAD_MAX_BYTES:
            return self.json_message(
                f"Image is larger than {UPLOAD_MAX_BYTES // (1024 * 1024)} MB", 413)

        key = manager.images.key_for(item.name, item.gtin)
        try:
            record = await manager.images.async_set_from_bytes(key, data)
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("storing photo for %s failed: %s", item_id, err)
            return self.json_message(f"Could not store the photo: {err}", 500)

        await manager.async_refresh()
        return self.json({
            "success": True,
            "item_id": item_id,
            "image_url": manager.images.url_for(item.name, item.gtin),
            "source": record.source,
        })
