"""Runtime manager for Quick Shopping List."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any
import uuid

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_point_in_time
from homeassistant.util import dt as dt_util

from .classify import classify
from .const import (
    CAPTURE_SESSION_TIMEOUT,
    DEFAULT_CAPTURE_SESSION_ID,
    DEFAULT_STORE,
    DEFAULT_WALK_ORDER_FALLBACK,
    DEFAULT_WALK_ORDERS,
    DEPARTMENT_LABELS,
    DEPARTMENT_SLUGS,
    EVENT_ACTION_ADDED,
    EVENT_ACTION_DELETED,
    EVENT_ACTION_UPDATED,
    EVENT_ITEM_CHANGED,
    ITEM_STATUS_ACTIVE,
    ITEM_STATUS_PURCHASED,
    ITEM_STATUSES,
    SNOOZE_HOURS_DEFAULT,
)
from .models import ShoppingListItemRecord
from .storage import ShoppingListStore


def rollup_key(name: str) -> str:
    """Collapse spellings of the same item onto one key.

    The purchased archive holds the SAME item written several ways over months -
    "Dog chews"/"dog chews", "Alex moisturizer"/"Alex\u2019s moisturizer",
    "Rex dog food"/"Rex\u2019s dog food". Casing, possessives and stray
    punctuation are noise; the item is the same.

    Used for DISPLAY only. Nothing is merged or deleted in storage - each row is
    a separate real purchase, and how often something is bought is the signal
    trip prediction would need later. Collapsing the view keeps that history and
    makes the frequency visible instead of burying it.
    """
    text = (name or "").lower().strip()
    text = re.sub(r"[\u2019']s\b", "", text)      # possessives, straight or curly
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class QuickShoppingListManager:
    """Coordinate storage and dashboard payloads."""

    def __init__(self, store: ShoppingListStore) -> None:
        """Initialize manager."""
        self.store = store
        # Set during setup. Kept as an injected attribute rather than imported
        # so coordinator.py has no runtime dependency on images.py, which
        # imports rollup_key from here.
        self.images: Any = None
        self.add_sensor_entities = None
        self.add_select_entities = None
        self.item_sensor_entities: dict[str, Any] = {}
        self.item_select_entities: dict[str, Any] = {}
        self.capture_session_entity = None
        self.capture_sessions: dict[str, dict[str, str | None]] = {}
        self._capture_session_unsubs: dict[str, Any] = {}
        self._snooze_unsub = None

    def list_items(self) -> list[ShoppingListItemRecord]:
        """Return all items."""
        return list(self.store.items.values())

    def get_item(self, item_id: str) -> ShoppingListItemRecord | None:
        """Return a single item."""
        return self.store.items.get(item_id)

    def is_snoozed(self, item: ShoppingListItemRecord,
                   now: datetime | None = None) -> bool:
        """True while an ACTIVE item is hidden by a snooze that has not run out.

        Derived on every read rather than cleared by a timer, so a missed or
        cancelled wake-up can never leave an item hidden: once the time passes,
        every view shows it again. The timer below only pushes that change to
        the entities without waiting for someone to look.
        """
        if item.status != ITEM_STATUS_ACTIVE or not item.snoozed_until:
            return False
        until = dt_util.parse_datetime(item.snoozed_until)
        return until is not None and until > (now or dt_util.now())

    async def async_snooze_item(self, item_id: str,
                                hours: float = SNOOZE_HOURS_DEFAULT) -> ShoppingListItemRecord:
        """Hide an active item for `hours`. It stays active - see const.py."""
        current = self.get_item(item_id)
        if current is None:
            raise ValueError(f"Unknown item_id: {item_id}")
        if current.status != ITEM_STATUS_ACTIVE:
            raise ValueError("Only an active item can be snoozed.")
        if hours <= 0:
            raise ValueError("hours must be more than zero.")
        now = dt_util.now()
        updated = replace(current,
                          snoozed_until=(now + timedelta(hours=hours)).isoformat(),
                          updated_at=now.isoformat())
        self.store.items[item_id] = updated
        await self.store.async_save()
        await self.async_refresh()
        self.async_schedule_snooze_wake()
        return updated

    async def async_unsnooze_item(self, item_id: str) -> ShoppingListItemRecord:
        """Put a snoozed item back on the list now."""
        current = self.get_item(item_id)
        if current is None:
            raise ValueError(f"Unknown item_id: {item_id}")
        updated = replace(current, snoozed_until=None,
                          updated_at=dt_util.now().isoformat())
        self.store.items[item_id] = updated
        await self.store.async_save()
        await self.async_refresh()
        self.async_schedule_snooze_wake()
        return updated

    def async_schedule_snooze_wake(self) -> None:
        """One timer, for the earliest snooze still running.

        Re-armed after every change and after every wake, so it always points at
        the next expiry. Nothing depends on it firing - is_snoozed() is the
        truth - it only refreshes the entities when an item comes back.
        """
        if self._snooze_unsub is not None:
            self._snooze_unsub()
            self._snooze_unsub = None
        now = dt_util.now()
        upcoming = []
        for item in self.list_items():
            if self.is_snoozed(item, now):
                until = dt_util.parse_datetime(item.snoozed_until)
                if until is not None:
                    upcoming.append(until)
        if not upcoming:
            return

        async def _wake(_now: datetime) -> None:
            self._snooze_unsub = None
            await self.async_refresh()
            self.async_schedule_snooze_wake()

        self._snooze_unsub = async_track_point_in_time(
            self.store.hass, _wake, min(upcoming) + timedelta(seconds=1))

    def async_shutdown(self) -> None:
        """Cancel the snooze timer on unload."""
        if self._snooze_unsub is not None:
            self._snooze_unsub()
            self._snooze_unsub = None

    def get_item_state(self, item_id: str) -> dict[str, Any]:
        """Return Home Assistant state payload for an item."""
        item = self.get_item(item_id)
        if item is None:
            return {"state": None, "attributes": {}}
        return {
            "state": item.status,
            "attributes": {
                "item_id": item.item_id,
                "quantity": item.quantity,
                "notes": item.notes,
                "created_at": item.created_at,
                "updated_at": item.updated_at,
                "purchased_at": item.purchased_at,
                "source": item.source,
                "voice_transcript": item.voice_transcript,
                "tags": item.tags,
                "store": item.store,
                "department": item.department,
                "gtin": item.gtin,
                "snoozed_until": item.snoozed_until,
                "snoozed": self.is_snoozed(item),
            },
        }

    def get_item_icon(self, item_id: str) -> str:
        """Return the icon for an item."""
        item = self.get_item(item_id)
        if item is None:
            return "mdi:cart-outline"
        return "mdi:cart-check" if item.status == ITEM_STATUS_PURCHASED else "mdi:cart-outline"

    def get_item_store(self, item_id: str) -> str:
        """Return the store an item belongs to.

        Reads the field. The tags[0] fallback stays only for an item written by
        an older build that has not been through migrate_item yet - belt and
        braces during the dual-write window, removable with the tag.
        """
        item = self.get_item(item_id)
        if item is None:
            return DEFAULT_STORE
        if item.store:
            return item.store
        return item.tags[0] if item.tags else DEFAULT_STORE

    @staticmethod
    def _validate_department(department: str | None) -> str:
        """Refuse a department outside the vocabulary.

        A free-text department would group under a heading no walk order knows
        about, so the item would render in a section that sorts nowhere - which
        looks like the item was lost. "" is valid and means unclassified.
        """
        if not department:
            return ""
        value = str(department).strip()
        if value and value not in DEPARTMENT_SLUGS:
            raise ValueError(
                f"Unknown department: {value!r}. "
                f"Expected one of {', '.join(DEPARTMENT_SLUGS)} or empty."
            )
        return value

    def get_walk_order(self, store: str) -> list[str]:
        """The department sequence for one store.

        A stored override wins; otherwise the seed for that store; otherwise the
        canonical vocabulary order. Only overrides are persisted, so a store
        nobody has customised keeps tracking the seed as the seed improves.
        """
        override = self.store.walk_orders.get(store)
        if override:
            return list(override)
        return list(DEFAULT_WALK_ORDERS.get(store, DEFAULT_WALK_ORDER_FALLBACK))

    async def async_set_walk_order(self, store: str,
                                   departments: list[str]) -> list[str]:
        """Replace one store's walk order.

        Unknown slugs are refused rather than dropped: silently discarding one
        leaves the caller believing an order was saved that was not, and the
        difference only shows up mid-aisle.

        A PARTIAL order is fine and expected - a store lists only what it has.
        Departments left out still render, at the end, beside the unclassified.
        An empty list means "go back to the seed", not "no departments".
        """
        store = str(store or "").strip() or DEFAULT_STORE
        seen: set[str] = set()
        cleaned: list[str] = []
        for raw in departments or []:
            slug = str(raw).strip()
            if not slug:
                continue
            if slug not in DEPARTMENT_SLUGS:
                raise ValueError(
                    f"Unknown department: {slug!r}. "
                    f"Expected one of {', '.join(DEPARTMENT_SLUGS)}."
                )
            if slug in seen:
                continue
            seen.add(slug)
            cleaned.append(slug)
        if cleaned:
            self.store.walk_orders[store] = cleaned
        else:
            self.store.walk_orders.pop(store, None)
        await self.store.async_save()
        await self.async_refresh()
        return self.get_walk_order(store)

    def purchased_rollup(self) -> list[dict[str, Any]]:
        """Purchased history, one line per item, newest first.

        Each group carries its `count` and `last_purchased`, so five separate
        buys of dog chews since May read as one line saying so, rather than five
        identical rows. The underlying rows are untouched.

        The displayed name is the MOST RECENT spelling - if the last time you
        wrote it was "Dog chews", that is what it says.
        """
        groups: dict[str, dict[str, Any]] = {}
        for item in self.list_items():
            if item.status != ITEM_STATUS_PURCHASED:
                continue
            key = rollup_key(item.name)
            when = item.purchased_at or item.updated_at or ""
            g = groups.get(key)
            if g is None:
                groups[key] = {
                    "key": key, "name": item.name, "count": 1,
                    "gtin": item.gtin,
                    "last_purchased": when, "store": item.store,
                    "department": item.department,
                    "item_ids": [item.item_id],
                    "_newest": when,
                }
                continue
            g["count"] += 1
            g["item_ids"].append(item.item_id)
            if when >= g["_newest"]:
                # Newest wins for the label, the store and the department too -
                # they are the most likely to be right.
                g["_newest"] = when
                g["name"] = item.name
                g["last_purchased"] = when
                g["store"] = item.store
                g["gtin"] = item.gtin
                g["department"] = item.department or g["department"]
        out = sorted(groups.values(), key=lambda g: g["_newest"], reverse=True)
        for g in out:
            g.pop("_newest", None)
            self._with_image(g)
            # newest first, so an undo puts back the most recent buy
            g["item_ids"] = sorted(
                g["item_ids"],
                key=lambda i: (self.store.items[i].purchased_at
                               or self.store.items[i].updated_at or ""),
                reverse=True)
        return out

    async def async_classify_unsorted(self, include_purchased: bool = False,
                                      dry_run: bool = False) -> dict[str, Any]:
        """Run the classifier over items that have no department yet.

        Classification normally happens ON ADD and never retroactively, so every
        item added before the classifier existed sits unsorted forever unless
        something touches it. This is that something - and it is worth keeping
        rather than being a one-off script, because every time the keyword dict
        learns a word there is a fresh crop of items it can now place.

        Only ever FILLS IN a blank department; it never overwrites one you set,
        so running it twice is safe and running it after a manual correction
        cannot undo that correction.

        `updated_at` is deliberately NOT touched. This is a backfill, not an
        edit - bumping the timestamp on a hundred historical rows would destroy
        the only signal saying when each was really last handled.
        """
        classified: list[dict[str, str]] = []
        remaining: list[dict[str, str]] = []
        for item_id, item in list(self.store.items.items()):
            if item.department:
                continue
            if item.status != ITEM_STATUS_ACTIVE and not include_purchased:
                continue
            slug = classify(item.name)
            row = {"item_id": item_id, "name": item.name,
                   "status": item.status, "store": item.store}
            if slug:
                classified.append({**row, "department": slug})
                if not dry_run:
                    self.store.items[item_id] = replace(item, department=slug)
            else:
                remaining.append(row)
        if classified and not dry_run:
            await self.store.async_save()
            await self.async_refresh()
        return {
            "dry_run": dry_run,
            "include_purchased": include_purchased,
            "classified_count": len(classified),
            "still_unsorted_count": len(remaining),
            "classified": classified,
            "still_unsorted": remaining,
        }

    def group_active_items(self, store: str) -> list[dict[str, Any]]:
        """Active items for one store, bucketed by department in walk order.

        Empty departments are omitted. Anything whose department is unset, or is
        set to something this store's order does not mention, lands in a final
        `Unsorted` bucket - VISIBLE, never dropped. An item you need to buy
        disappearing because its department was missing from a list is the one
        failure this feature cannot have.
        """
        now = dt_util.now()
        items = [
            item for item in self.list_items()
            if item.status == ITEM_STATUS_ACTIVE
            and not self.is_snoozed(item, now)
            and (store == DEFAULT_STORE
                 or self.get_item_store(item.item_id) == store)
        ]
        order = self.get_walk_order(store)
        buckets: dict[str, list[dict[str, Any]]] = {slug: [] for slug in order}
        leftovers: list[dict[str, Any]] = []
        for item in items:
            row = self._with_image(item.as_dict())
            if item.department and item.department in buckets:
                buckets[item.department].append(row)
            else:
                leftovers.append(row)
        groups = [
            {"department": slug,
             "label": DEPARTMENT_LABELS.get(slug, slug),
             "items": buckets[slug]}
            for slug in order if buckets[slug]
        ]
        if leftovers:
            groups.append({"department": "", "label": "Unsorted",
                           "items": leftovers})
        return groups

    def _store_tags(self, store: str, tags: list[str] | None,
                    previous_store: str = "") -> list[str]:
        """Mirror the store into tags[0] - the dual-write half of minor 2.

        Everything that still reads tags (the panel badge, the filter chips)
        keeps working, and a rollback finds the store where it left it. Drop
        this together with the tag itself in a later release.

        `previous_store` must be passed on an update, or the OLD store survives
        as a trailing tag and the item shows up under two stores in the panel's
        filter chips. Caught by the verification suite, not by review.
        """
        drop = {v for v in (store, previous_store) if v}
        rest = [t for t in self._normalize_tags(tags) if t not in drop]
        if not store or store == DEFAULT_STORE:
            return rest
        return [store, *rest]

    def _normalize_tags(self, tags: list[str] | None) -> list[str]:
        """Normalize item tags."""
        if not tags:
            return []
        normalized: list[str] = []
        seen: set[str] = set()
        for raw_tag in tags:
            tag = str(raw_tag).strip()
            if not tag:
                continue
            key = tag.casefold()
            if key in seen:
                continue
            seen.add(key)
            normalized.append(tag)
        return normalized

    async def async_add_item_entity(self, item_id: str) -> None:
        """Create and add item entities if possible."""
        if item_id not in self.item_sensor_entities and self.add_sensor_entities is not None:
            from .sensor import QuickShoppingListItemSensor

            entity = QuickShoppingListItemSensor(self, item_id)
            self.item_sensor_entities[item_id] = entity
            self.add_sensor_entities([entity])

        if item_id not in self.item_select_entities and self.add_select_entities is not None:
            from .select import QuickShoppingListItemStoreSelect

            entity = QuickShoppingListItemStoreSelect(self, item_id)
            self.item_select_entities[item_id] = entity
            self.add_select_entities([entity])

    async def async_remove_item_entity(self, item_id: str) -> None:
        """Remove an item's entities from the state machine AND the registry.

        async_remove() alone is not enough: for an entity with a unique_id the
        entity-registry entry survives, HA restores it on the next start, and it
        sits there unavailable forever. Two entities per item and a delete on
        every clear_purchased, so these accumulated fast.
        """
        await self._async_remove_entity(self.item_sensor_entities.pop(item_id, None))
        await self._async_remove_entity(self.item_select_entities.pop(item_id, None))

    async def _async_remove_entity(self, entity: Any) -> None:
        if entity is None or not getattr(entity, "entity_id", None):
            return
        entity_id = entity.entity_id
        await entity.async_remove()
        registry = er.async_get(self.store.hass)
        if registry.async_get(entity_id) is not None:
            registry.async_remove(entity_id)

    async def async_refresh(self) -> None:
        """Refresh registered item entities."""
        for entity in self.item_sensor_entities.values():
            entity.async_write_ha_state()
        for entity in self.item_select_entities.values():
            entity.async_write_ha_state()
        if self.capture_session_entity is not None:
            self.capture_session_entity.async_write_ha_state()

    def generate_conversation_id(self) -> str:
        """Generate a new conversation ID for Assist capture mode."""
        return f"quick-shopping-list-{uuid.uuid4().hex}"

    def _normalize_conversation_id(self, conversation_id: str | None) -> str:
        """Normalize empty conversation IDs to the global fallback."""
        return conversation_id or DEFAULT_CAPTURE_SESSION_ID

    def _get_capture_session(
        self, conversation_id: str | None = None
    ) -> dict[str, str | None] | None:
        """Return one session record."""
        session_id = self._normalize_conversation_id(conversation_id)
        return self.capture_sessions.get(session_id)

    def is_capture_session_active(self, conversation_id: str | None = None) -> bool:
        """Return whether capture mode is active."""
        session = self._get_capture_session(conversation_id)
        if not session:
            return False
        expires_at_raw = session.get("expires_at")
        if not expires_at_raw:
            return False
        expires_at = dt_util.parse_datetime(expires_at_raw)
        if expires_at is None:
            return False
        return expires_at > dt_util.now()

    def get_capture_session_state(self) -> dict[str, Any]:
        """Return Home Assistant state payload for capture mode."""
        active_sessions = [
            {
                "conversation_id": conversation_id,
                **session,
            }
            for conversation_id, session in self.capture_sessions.items()
            if self.is_capture_session_active(conversation_id)
        ]
        latest_session = (
            max(active_sessions, key=lambda session: session.get("updated_at") or "")
            if active_sessions
            else None
        )
        return {
            "state": "active" if active_sessions else "idle",
            "attributes": {
                "started_at": latest_session.get("started_at") if latest_session else None,
                "updated_at": latest_session.get("updated_at") if latest_session else None,
                "expires_at": latest_session.get("expires_at") if latest_session else None,
                "source": latest_session.get("source") if latest_session else "",
                "reason": latest_session.get("reason") if latest_session else "",
                "active_sessions": len(active_sessions),
                "conversation_ids": [
                    session["conversation_id"] for session in active_sessions
                ],
                "timeout_minutes": int(CAPTURE_SESSION_TIMEOUT.total_seconds() // 60),
                "target_tag": latest_session.get("target_tag") if latest_session else None,
            },
        }

    async def async_start_capture_session(
        self,
        *,
        conversation_id: str | None = None,
        source: str = "assist",
        target_tag: str | None = None,
    ) -> None:
        """Start or extend shopping capture mode."""
        session_id = self._normalize_conversation_id(conversation_id)
        now = dt_util.now()
        existing = self._get_capture_session(session_id)
        normalized_target_tags = self._normalize_tags([target_tag]) if target_tag else []
        normalized_target_tag = normalized_target_tags[0] if normalized_target_tags else None
        self.capture_sessions[session_id] = {
            "started_at": (
                existing.get("started_at")
                if existing and self.is_capture_session_active(session_id)
                else now.isoformat()
            ),
            "updated_at": now.isoformat(),
            "expires_at": (now + CAPTURE_SESSION_TIMEOUT).isoformat(),
            "source": source,
            "reason": "active",
            "target_tag": (
                normalized_target_tag
                if normalized_target_tag is not None
                else (existing.get("target_tag") if existing else None)
            ),
        }
        self._schedule_capture_session_expiry(session_id)
        await self.async_refresh()

    async def async_stop_capture_session(
        self,
        *,
        conversation_id: str | None = None,
        reason: str = "stopped",
    ) -> None:
        """Stop shopping capture mode."""
        session_id = self._normalize_conversation_id(conversation_id)
        unsub = self._capture_session_unsubs.pop(session_id, None)
        if unsub is not None:
            unsub()
        session = self._get_capture_session(session_id) or {}
        session["updated_at"] = dt_util.now().isoformat()
        session["expires_at"] = None
        session["reason"] = reason
        self.capture_sessions[session_id] = session
        await self.async_refresh()

    def _schedule_capture_session_expiry(self, conversation_id: str) -> None:
        """Schedule automatic capture-mode expiry."""
        unsub = self._capture_session_unsubs.pop(conversation_id, None)
        if unsub is not None:
            unsub()
        session = self._get_capture_session(conversation_id)
        if not session or not session.get("expires_at"):
            return
        expires_at = dt_util.parse_datetime(session["expires_at"])
        if expires_at is None:
            return
        self._capture_session_unsubs[conversation_id] = async_call_later(
            self.store.hass,
            max((expires_at - dt_util.now()).total_seconds(), 0),
            lambda now: self._async_handle_capture_session_expiry(conversation_id, now),
        )

    async def _async_handle_capture_session_expiry(
        self, conversation_id: str, _now: Any
    ) -> None:
        """Expire capture mode when the timeout elapses."""
        self._capture_session_unsubs.pop(conversation_id, None)
        if self.is_capture_session_active(conversation_id):
            return
        await self.async_stop_capture_session(
            conversation_id=conversation_id,
            reason="timeout",
        )

    async def async_add_item(
        self,
        *,
        name: str,
        quantity: str = "",
        notes: str = "",
        source: str = "manual",
        voice_transcript: str = "",
        tags: list[str] | None = None,
        product_id: str = "",
        gtin: str = "",
        store: str = "",
        department: str = "",
    ) -> ShoppingListItemRecord:
        """Add one shopping list item."""
        department = self._validate_department(department)
        # Only guess when nothing was given. A pantry push always carries its
        # Product's department, so this only ever fires for free text - which is
        # the only kind of item a DIY list contains.
        if not department:
            department = classify(name)
        # A caller still passing tags=["Costco"] and no store gets the old
        # behaviour read the new way, so the pantry and the panel can migrate
        # independently of each other.
        normalized_tags = self._normalize_tags(tags)
        store = (store or (normalized_tags[0] if normalized_tags else "")).strip()
        now = dt_util.now().isoformat()
        record = ShoppingListItemRecord(
            item_id=f"quick_shopping_list_{uuid.uuid4().hex}",
            name=name.strip(),
            quantity=quantity.strip(),
            notes=notes.strip(),
            status=ITEM_STATUS_ACTIVE,
            created_at=now,
            updated_at=now,
            source=source,
            voice_transcript=voice_transcript.strip(),
            tags=self._store_tags(store, normalized_tags),
            product_id=product_id,
            gtin=str(gtin or "").strip(),
            store=store,
            department=department,
        )
        self.store.items[record.item_id] = record
        await self.store.async_save()
        self._fire_item_changed(EVENT_ACTION_ADDED, record)
        await self.async_add_item_entity(record.item_id)
        await self.async_refresh()
        self._schedule_image_lookup(record)
        return record

    async def async_update_item(self, item_id: str, **updates: Any) -> ShoppingListItemRecord:
        """Update one item."""
        current = self.get_item(item_id)
        if current is None:
            raise ValueError(f"Unknown item_id: {item_id}")

        next_status = updates.get("status", current.status)
        if next_status not in ITEM_STATUSES:
            raise ValueError(f"Unsupported status: {next_status}")

        normalized = dict(updates)
        for key in ("name", "quantity", "notes", "voice_transcript"):
            if key in normalized and normalized[key] is not None:
                normalized[key] = normalized[key].strip()
        if "department" in normalized:
            normalized["department"] = self._validate_department(normalized["department"])
        # Store and tags are two views of one fact during the dual-write window,
        # so a write to either has to move both or they drift apart - and the
        # panel reads one while the select entity reads the other.
        if "store" in normalized:
            normalized["store"] = str(normalized["store"] or "").strip()
            # Fall back to the tag when the record predates migration, so the
            # old value is still recognised and dropped.
            previous = current.store or (current.tags[0] if current.tags else "")
            normalized["tags"] = self._store_tags(
                normalized["store"], normalized.get("tags", current.tags),
                previous_store=previous)
        elif "tags" in normalized:
            normalized["tags"] = self._normalize_tags(normalized["tags"])
            normalized["store"] = normalized["tags"][0] if normalized["tags"] else ""
        normalized["updated_at"] = dt_util.now().isoformat()
        if next_status == ITEM_STATUS_PURCHASED and "purchased_at" not in normalized:
            normalized["purchased_at"] = dt_util.now().isoformat()
        if next_status == ITEM_STATUS_ACTIVE:
            normalized["purchased_at"] = None
        # A status change ends a snooze. Buying a snoozed item must not leave a
        # stale snooze to hide it again if it is put back.
        if next_status != current.status:
            normalized["snoozed_until"] = None

        updated = replace(current, **normalized)
        self.store.items[item_id] = updated
        await self.store.async_save()
        self._fire_item_changed(EVENT_ACTION_UPDATED, updated, previous=current)
        await self.async_refresh()
        # A rename is a change of identity, so the picture key moves with it.
        # Without this a row goes blank on a typo fix and stays blank until
        # somebody runs the backfill.
        if updated.name != current.name:
            self._schedule_image_lookup(updated)
        if updated.snoozed_until != current.snoozed_until:
            self.async_schedule_snooze_wake()
        return updated

    async def async_delete_item(self, item_id: str) -> None:
        """Delete one item."""
        if item_id not in self.store.items:
            raise ValueError(f"Unknown item_id: {item_id}")
        removed = self.store.items.pop(item_id)
        await self.store.async_save()
        self._fire_item_changed(EVENT_ACTION_DELETED, removed)
        await self.async_remove_item_entity(item_id)
        await self.async_refresh()

    async def async_clear_purchased(self) -> int:
        """Remove all purchased items."""
        purchased_ids = [
            item_id
            for item_id, item in self.store.items.items()
            if item.status == ITEM_STATUS_PURCHASED
        ]
        removed = [self.store.items.pop(item_id) for item_id in purchased_ids]
        await self.store.async_save()
        for item in removed:
            self._fire_item_changed(EVENT_ACTION_DELETED, item)
        for item_id in purchased_ids:
            await self.async_remove_item_entity(item_id)
        await self.async_refresh()
        return len(purchased_ids)

    def _fire_item_changed(self, action: str, item: ShoppingListItemRecord,
                           previous: ShoppingListItemRecord | None = None) -> None:
        """Announce a saved item write on the HA bus.

        Fired AFTER the save, so a listener that reads the list back sees the
        write. On an update the previous status, store and tags ride along, so
        a listener can tell "Walmart -> Costco" from "already Costco, quantity
        edited" without keeping its own copy of the list.
        """
        data: dict[str, Any] = {
            "action": action,
            "item_id": item.item_id,
            "name": item.name,
            "quantity": item.quantity,
            "status": item.status,
            "store": item.store,
            "tags": list(item.tags),
            "product_id": item.product_id,
            "source": item.source,
        }
        if previous is not None:
            data["previous_status"] = previous.status
            data["previous_store"] = previous.store
            data["previous_tags"] = list(previous.tags)
        self.store.hass.bus.async_fire(EVENT_ITEM_CHANGED, data)

    def _schedule_image_lookup(self, item: ShoppingListItemRecord) -> None:
        """Look for a picture in the background, if this item has none yet.

        Deliberately NOT awaited by the add. A network round trip belongs
        nowhere near the path between typing a name and seeing it on the list,
        and the picture arriving a second later costs nothing - the panel
        re-reads shortly after an add.
        """
        if self.images is None:
            return
        hass = self.store.hass
        hass.async_create_background_task(
            self.images.async_autofill(item.name, item.gtin, item.department),
            f"quick_shopping_list image lookup {item.item_id}",
        )

    def _with_image(self, data: dict[str, Any]) -> dict[str, Any]:
        """Attach the picture URL to one item dict on its way out."""
        if self.images is None:
            data["image_url"] = ""
            return data
        return self.images.decorate(data)

    async def async_refresh_images(self, include_purchased: bool = False) -> dict[str, Any]:
        """Fill in pictures for items that have none.

        The backfill counterpart of the lookup on add - same reason
        classify_unsorted exists. Every item added before pictures existed has
        no entry in the library, and nothing else would ever go looking.

        Runs in sequence, throttled inside the library: 150 items is about
        three minutes of polite requests, and this is a background chore
        nobody is watching.
        """
        filled: list[dict[str, str]] = []
        missing: list[str] = []
        if self.images is None:
            return {"filled_count": 0, "still_without_count": 0,
                    "filled": [], "still_without": []}
        seen: set[str] = set()
        for item in self.list_items():
            if item.status != ITEM_STATUS_ACTIVE and not include_purchased:
                continue
            key = self.images.key_for(item.name, item.gtin)
            if key in seen:
                continue
            seen.add(key)
            if key in self.images.entries:
                continue
            record = await self.images.async_autofill(
                item.name, item.gtin, item.department)
            if record is not None and record.filename:
                filled.append({"name": item.name, "picture": record.label or ""})
            else:
                missing.append(item.name)
        if filled:
            await self.async_refresh()
        return {
            "filled_count": len(filled),
            "still_without_count": len(missing),
            "filled": filled,
            "still_without": missing,
        }

    def get_dashboard_payload(self) -> dict[str, Any]:
        """Return dashboard-oriented payload."""
        now = dt_util.now()
        records = self.list_items()
        snoozed_ids = {r.item_id for r in records if self.is_snoozed(r, now)}
        items = [self._with_image(item.as_dict()) for item in records]
        # Snoozed items are still ACTIVE, but they are not what "on the list"
        # means to someone standing in the shop - so they travel separately and
        # every count below is of the visible ones.
        active_items = [item for item in items
                        if item["status"] == ITEM_STATUS_ACTIVE
                        and item["item_id"] not in snoozed_ids]
        snoozed_items = sorted(
            (item for item in items if item["item_id"] in snoozed_ids),
            key=lambda item: item["snoozed_until"])
        purchased_items = [
            item for item in items if item["status"] == ITEM_STATUS_PURCHASED
        ]
        available_tags = sorted(
            {
                tag
                for item in items
                for tag in item.get("tags", [])
                if str(tag).strip()
            },
            key=str.casefold,
        )
        active_items.sort(key=lambda item: (item["created_at"], item["item_id"]), reverse=True)
        purchased_items.sort(
            key=lambda item: ((item["purchased_at"] or item["updated_at"]), item["item_id"]),
            reverse=True,
        )
        items = active_items + snoozed_items + purchased_items
        stores = sorted(
            {item.get("store") for item in items if item.get("store")},
            key=str.casefold,
        )
        return {
            "items": items,
            "active_items": active_items,
            "snoozed_items": snoozed_items,
            # When the panel should look again: the earliest snooze to run out.
            "next_unsnooze": snoozed_items[0]["snoozed_until"] if snoozed_items else None,
            "purchased_items": purchased_items,
            "available_tags": available_tags,
            # The vocabulary and the orders travel with the payload so the panel
            # never needs a second round trip to render a grouped list.
            "departments": [{"slug": slug, "label": label}
                            for slug, label in DEPARTMENT_LABELS.items()],
            "walk_orders": {store: self.get_walk_order(store)
                            for store in [DEFAULT_STORE, *stores]},
            # Grouping is done HERE, not in the panel. It used to be written
            # twice - once in tested Python that nothing called, once in
            # untested JS that did all the work - which is exactly backwards.
            # Every store is grouped up front so switching the filter needs no
            # round trip; only ACTIVE items are grouped, so the duplication
            # across "All" and a store is a few dozen dicts at most.
            "grouped": {store: self.group_active_items(store)
                        for store in [DEFAULT_STORE, *stores]},
            # Purchased history collapsed for DISPLAY. purchased_items above is
            # untouched and still holds every row.
            "purchased_rollup": self.purchased_rollup(),
            "summary": {
                "total_items": len(items),
                "active_items": len(active_items),
                "snoozed_items": len(snoozed_items),
                "purchased_items": len(purchased_items),
                "tagged_items": sum(1 for item in items if item.get("tags")),
                "unsorted_items": sum(1 for item in active_items
                                      if not item.get("department")),
                "purchased_distinct": len(self.purchased_rollup()),
                "virtual_lists": len(available_tags),
            },
        }
