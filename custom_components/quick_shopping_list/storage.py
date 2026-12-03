"""Storage for Quick Shopping List."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import storage

from .const import STORAGE_KEY, STORAGE_VERSION_MAJOR, STORAGE_VERSION_MINOR
from .models import ShoppingListItemRecord


def migrate_item(data: dict) -> dict:
    """Bring one stored item up to storage minor 2.

    Minor 2 lifts the store out of `tags[0]` into its own field. Until then the
    store was POSITION-ENCODED: get_item_store() returned tags[0], and the store
    selector replaced the entire tag list - so any second tag either corrupted
    the store reading or was silently wiped the first time someone touched the
    dropdown. That is why `department` cannot be a tag either.

    Two deliberate choices:

    1. The tag is LEFT IN PLACE. This is a dual-write, not a move. `from_dict`
       prunes keys it does not know, so an older build ignores `store` entirely
       and falls back to reading the tag - and if the tag were gone, a rollback
       would lose every store assignment with no way to recover it. The tag is
       dropped in a later release, once a rollback is no longer wanted.

    2. tags[0] migrates VERBATIM, even when it is not in STORE_OPTIONS. Four
       live items carry `OldStore`, `HEB` and `MC` - stores that were dropped from
       the vocabulary at some point and orphaned. get_item_store() returns those
       values today, so preserving them is what "change nothing but the shape"
       means. Coercing them to "All" during a migration would silently destroy
       four real assignments.
    """
    if data.get("store"):
        return data
    tags = data.get("tags") or []
    if tags:
        data = dict(data)
        data["store"] = str(tags[0])
    return data


class ShoppingListStore:
    """Persistence layer for shopping list items."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize storage."""
        self.hass = hass
        self._store = storage.Store(
            hass,
            STORAGE_VERSION_MAJOR,
            STORAGE_KEY,
            minor_version=STORAGE_VERSION_MINOR,
        )
        self.items: dict[str, ShoppingListItemRecord] = {}
        # store name -> ordered department slugs. Only OVERRIDES are persisted;
        # a store with no entry falls back to the seed in const, so improving a
        # seed in code still reaches every store nobody has customised.
        self.walk_orders: dict[str, list[str]] = {}

    async def async_load(self) -> None:
        """Load persisted items."""
        data = await self._store.async_load()
        if data is None:
            return
        self.items = {
            item_data["item_id"]: ShoppingListItemRecord.from_dict(migrate_item(item_data))
            for item_data in data.get("items", [])
        }
        self.walk_orders = {
            str(store): [str(d) for d in departments]
            for store, departments in (data.get("walk_orders") or {}).items()
        }

    async def async_save(self) -> None:
        """Save persisted items."""
        await self._store.async_save(
            {
                "items": [item.as_dict() for item in self.items.values()],
                "walk_orders": self.walk_orders,
            }
        )
