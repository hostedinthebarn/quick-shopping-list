"""Models for Quick Shopping List."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields as _dc_fields
from typing import Any


@dataclass(slots=True)
class ShoppingListItemRecord:
    """Persisted shopping list item."""

    item_id: str
    name: str
    quantity: str = ""
    status: str = "active"
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""
    purchased_at: str | None = None
    source: str = "manual"
    voice_transcript: str = ""
    tags: list[str] = field(default_factory=list)
    product_id: str = ""   # optional link to a pantry_inventory Product
    # The retail barcode, when the pantry pushed this item. Carried on the
    # ephemeral item rather than looked up from the pantry because the coupling
    # runs one way - the list must never call back into the pantry.
    # It exists for one reason: an exact Open Food Facts picture beats a guess
    # from the name.
    gtin: str = ""
    # The store this item belongs to. Lifted out of tags[0] in storage minor 2.
    # DUAL-WRITTEN to tags[0] for now: from_dict below prunes keys an older
    # build does not know, so a rollback would ignore `store` entirely and read
    # the tag instead. Strip the tag only once a rollback is no longer wanted.
    store: str = ""
    # A department slug from const.DEPARTMENTS, or "" for not-yet-classified -
    # which is NOT the same as "other". See the note in const.py.
    department: str = ""
    # ISO time until which an ACTIVE item is hidden from the list. Past, empty
    # or on a purchased item it means nothing - it is compared on every read,
    # never trusted to have been cleared.
    snoozed_until: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ShoppingListItemRecord":
        """Create a record from stored data with defaults for new fields."""
        payload = dict(data)
        payload.setdefault("quantity", "")
        payload.setdefault("status", "active")
        payload.setdefault("notes", "")
        payload.setdefault("created_at", "")
        payload.setdefault("updated_at", "")
        payload.setdefault("purchased_at", None)
        payload.setdefault("source", "manual")
        payload.setdefault("voice_transcript", "")
        payload.setdefault("tags", [])
        payload.setdefault("product_id", "")
        payload.setdefault("gtin", "")
        payload.setdefault("store", "")
        payload.setdefault("department", "")
        payload.setdefault("snoozed_until", None)
        # Drop keys this build does not know about. Without this a field written
        # by a NEWER build makes this one raise TypeError on load - so adding
        # product_id would have made a downgrade impossible without hand-editing
        # .storage for a list in daily use.
        known = {f.name for f in _dc_fields(cls)}
        payload = {k: v for k, v in payload.items() if k in known}
        return cls(**payload)

    def as_dict(self) -> dict[str, Any]:
        """Serialize the record."""
        return asdict(self)
