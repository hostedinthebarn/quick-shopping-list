"""Pictures for shopping list items.

Two sources, in this order of authority:

1. A photo taken here, in the panel. Always wins, and an Open Food Facts
   lookup will never overwrite one.
2. Open Food Facts. By barcode when the item carries a GTIN (exact, no
   guessing); otherwise by name search, filtered to US products.

WHY THE KEY IS NOT THE ITEM ID. A list item is ephemeral - it goes active,
purchased, cleared - while the picture of a thing is durable. Keying on the
item would throw the picture away every time the milk was bought. So the
library is keyed on the IDENTITY:

    gtin:00643843806004   a scanned product, exact
    name:sourdough bread  free text, normalised the way rollup_key does it

which means picking a picture for "sourdough bread" once paints every future
sourdough bread on the list, forever, at no further cost.

WHY THE NAME SEARCH IS FILTERED TO THE US. Unfiltered, Open Food Facts sorts
by popularity across the whole database: "honey" returns granola bars and
"apples" returns cider vinegar, and a wrong picture is worse for this list
than no picture. With `countries_tags:"en:united-states"` the same queries
return honey and apples. Verified against the real list, 2026-09-06.

A LOOKUP THAT FINDS NOTHING IS RECORDED. Half of this list is DIY and
household - "2x6x10'", "Clorox wipes", "toilet brush" - and Open Food Facts
will never have any of it. Without a negative entry every dashboard render
would re-ask for the same nothing.
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import time
from functools import partial
from dataclasses import asdict, dataclass, fields as _dc_fields
from typing import Any
from urllib.parse import quote

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers import storage
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import (
    DEPARTMENTS_NO_LOOKUP,
    IMAGES_DIR_NAME,
    IMAGES_STATIC_PATH,
    IMAGES_STORAGE_KEY,
    IMAGES_STORAGE_VERSION_MAJOR,
    IMAGES_STORAGE_VERSION_MINOR,
    OFF_MAX_BYTES,
    OFF_MIN_INTERVAL,
    OFF_PRODUCT_URL,
    OFF_SEARCH_URL,
    OFF_TIMEOUT,
    OFF_USER_AGENT,
    UPLOAD_MAX_EDGE,
)

_LOGGER = logging.getLogger(__name__)

SOURCE_MANUAL = "manual"
SOURCE_OFF = "openfoodfacts"
SOURCE_NONE = "none"          # looked, found nothing - do not look again


@dataclass(slots=True)
class ImageRecord:
    """One picture, or one recorded absence of a picture."""

    key: str
    filename: str = ""            # "" when source is `none`
    source: str = SOURCE_NONE
    label: str = ""               # what Open Food Facts called it; provenance
    origin_url: str = ""
    updated_at: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImageRecord":
        known = {f.name for f in _dc_fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


def name_key(name: str) -> str:
    """Normalise a free-text name to its identity key.

    Deliberately the same normalisation as `rollup_key` in coordinator.py -
    "Dog chews" and "dog chews" are one thing on the purchased rollup, so they
    must be one thing here too, or the picture would look like it had been
    lost every time the spelling drifted.
    """
    from .coordinator import rollup_key

    return rollup_key(name)


class ImageLibrary:
    """Owns the picture store, the files on disk, and the Open Food Facts client."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = storage.Store(
            hass, IMAGES_STORAGE_VERSION_MAJOR, IMAGES_STORAGE_KEY,
            minor_version=IMAGES_STORAGE_VERSION_MINOR,
        )
        self.entries: dict[str, ImageRecord] = {}
        self.dir = hass.config.path(".storage", IMAGES_DIR_NAME)
        # One at a time, spaced out. Open Food Facts is a donated public
        # service and the search endpoint is the rate-limited one; a backfill
        # over 150 items must not arrive as 150 simultaneous requests.
        self._net_lock = asyncio.Lock()
        self._last_call = 0.0
        # Keys currently being filled, so a burst of renders cannot start the
        # same lookup several times over.
        self._in_flight: set[str] = set()

    # ---------- lifecycle ----------

    async def async_load(self) -> None:
        # exist_ok has to be passed by NAME: makedirs' second positional is
        # `mode`, so os.makedirs(path, True) quietly asks for mode 0o1.
        await self.hass.async_add_executor_job(
            partial(os.makedirs, self.dir, exist_ok=True))
        data = await self._store.async_load()
        if not data:
            return
        self.entries = {
            key: ImageRecord.from_dict(value)
            for key, value in (data.get("entries") or {}).items()
        }

    async def async_save(self) -> None:
        await self._store.async_save(
            {"entries": {k: v.as_dict() for k, v in self.entries.items()}}
        )

    # ---------- keys and urls ----------

    @staticmethod
    def key_for(name: str, gtin: str = "") -> str:
        """The identity key for an item.

        A GTIN beats a name: two products can share a name ("Premier protein")
        and only the barcode says which one is in the trolley.
        """
        code = (gtin or "").strip()
        if code:
            return f"gtin:{code}"
        return f"name:{name_key(name)}"

    def url_for(self, name: str, gtin: str = "") -> str:
        """Public URL of an item's picture, or "" when it has none."""
        record = self.entries.get(self.key_for(name, gtin))
        if record is None or not record.filename:
            return ""
        return f"{IMAGES_STATIC_PATH}/{record.filename}"

    def decorate(self, item: dict[str, Any]) -> dict[str, Any]:
        """Add `image_url` to an item dict on its way to the panel."""
        item["image_url"] = self.url_for(item.get("name", ""), item.get("gtin", ""))
        return item

    # ---------- Open Food Facts ----------

    async def _throttled(self, url: str) -> Any:
        """One request at a time, never faster than OFF_MIN_INTERVAL apart."""
        async with self._net_lock:
            wait = OFF_MIN_INTERVAL - (time.monotonic() - self._last_call)
            if wait > 0:
                await asyncio.sleep(wait)
            session = async_get_clientsession(self.hass)
            try:
                async with session.get(
                    url,
                    headers={"User-Agent": OFF_USER_AGENT},
                    timeout=aiohttp.ClientTimeout(total=OFF_TIMEOUT),
                ) as response:
                    if response.status == 404:
                        return None
                    if response.status != 200:
                        _LOGGER.debug("open food facts returned %s for %s",
                                      response.status, url)
                        return None
                    # OFF answers with text/plain on some endpoints, so the
                    # content-type check has to be off or valid JSON is refused.
                    return await response.json(content_type=None)
            except Exception as err:  # noqa: BLE001 - a picture is never worth an error
                _LOGGER.debug("open food facts lookup failed for %s: %s", url, err)
                return None
            finally:
                self._last_call = time.monotonic()

    async def async_candidates(self, name: str, gtin: str = "",
                               limit: int = 12) -> list[dict[str, str]]:
        """Pictures Open Food Facts offers for this item, best first.

        With a GTIN there is exactly one right answer and no ranking to do.
        Without one this is a search, so it returns several and lets a person
        choose - which is the only honest thing to do with a guess.
        """
        code = (gtin or "").strip()
        if code:
            data = await self._throttled(
                OFF_PRODUCT_URL.format(code=quote(code))
                + "?fields=code,product_name,brands,image_front_small_url"
            )
            product = (data or {}).get("product") or {}
            thumb = product.get("image_front_small_url")
            if not thumb:
                return []
            return [{
                "code": str(product.get("code") or code),
                "name": str(product.get("product_name") or ""),
                "label": _label(product.get("product_name"), product.get("brands")),
                "thumb_url": thumb,
            }]

        query = (name or "").strip()
        if not query:
            return []
        data = await self._throttled(
            OFF_SEARCH_URL.format(
                query=quote(f'{query} countries_tags:"en:united-states"'),
                size=max(limit, 1),
            )
        )
        out: list[dict[str, str]] = []
        for hit in (data or {}).get("hits") or []:
            thumb = hit.get("image_front_small_url")
            if not thumb:
                continue          # a hit with no picture is no use here
            out.append({
                "code": str(hit.get("code") or ""),
                "name": str(hit.get("product_name") or ""),
                "label": _label(hit.get("product_name"), hit.get("brands")),
                "thumb_url": thumb,
            })
        return out

    # ---------- writing ----------

    async def _async_write_file(self, data: bytes, suffix: str = "jpg") -> str:
        """Write bytes to a NEW filename and return it.

        Never reuses a filename. The static path is served with cache headers,
        so overwriting in place would leave every tablet showing the old
        picture until someone cleared their cache.
        """
        filename = f"{secrets.token_hex(8)}.{suffix}"
        path = os.path.join(self.dir, filename)

        def _write() -> None:
            with open(path, "wb") as handle:
                handle.write(data)

        await self.hass.async_add_executor_job(_write)
        return filename

    async def _async_remove_file(self, filename: str) -> None:
        if not filename:
            return
        path = os.path.join(self.dir, filename)

        def _remove() -> None:
            try:
                os.remove(path)
            except OSError:
                pass

        await self.hass.async_add_executor_job(_remove)

    async def _async_record(self, key: str, filename: str, source: str,
                            label: str = "", origin_url: str = "") -> ImageRecord:
        previous = self.entries.get(key)
        record = ImageRecord(
            key=key, filename=filename, source=source, label=label,
            origin_url=origin_url, updated_at=dt_util.now().isoformat(),
        )
        self.entries[key] = record
        await self.async_save()
        if previous is not None and previous.filename \
                and previous.filename != filename:
            await self._async_remove_file(previous.filename)
        return record

    async def async_set_from_url(self, key: str, url: str, *,
                                 label: str = "") -> ImageRecord | None:
        """Download a chosen Open Food Facts picture and keep it locally.

        Kept locally rather than hot-linked so the list still renders with the
        internet down, and so a public database editing its photos cannot
        change what the shopper sees mid-aisle.
        """
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                url,
                headers={"User-Agent": OFF_USER_AGENT},
                timeout=aiohttp.ClientTimeout(total=OFF_TIMEOUT),
            ) as response:
                if response.status != 200:
                    return None
                data = await response.content.read(OFF_MAX_BYTES + 1)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("image download failed for %s: %s", url, err)
            return None
        if not data or len(data) > OFF_MAX_BYTES:
            return None
        filename = await self._async_write_file(data)
        return await self._async_record(key, filename, SOURCE_OFF,
                                        label=label, origin_url=url)

    async def async_set_from_bytes(self, key: str, data: bytes) -> ImageRecord:
        """Store a photo taken here. Always wins over a looked-up picture."""
        shrunk = await self.hass.async_add_executor_job(_shrink, data)
        filename = await self._async_write_file(shrunk)
        return await self._async_record(key, filename, SOURCE_MANUAL)

    async def async_clear(self, key: str) -> None:
        """Forget a picture, and forget that we ever looked.

        Removing the entry entirely rather than leaving a `none` marker is
        deliberate: clearing is how you ask for another go.
        """
        record = self.entries.pop(key, None)
        if record is None:
            return
        await self.async_save()
        await self._async_remove_file(record.filename)

    # ---------- automatic fill ----------

    async def async_autofill(self, name: str, gtin: str = "",
                             department: str = "") -> ImageRecord | None:
        """Find and keep a picture for an item that has none.

        Takes the first candidate that has a picture AND whose name actually
        matches. Both halves were learned the hard way on the live list:

        Asking for exactly one candidate looked obvious and was wrong - the
        best-matching product is often one nobody has photographed, so "Raisin
        Bran" recorded a miss while the second hit had a good picture.

        Then, taking the top hit regardless of its name put saw palmetto next
        to "framing and trim blades for chop saw" and a bag of elbow pasta
        next to "2\u2019\u2019 pvc elbow". A confidently wrong picture is worse
        than a blank row, so `_matches` has to pass before anything is kept.

        This is deliberately stricter than the picker, which shows every
        candidate unfiltered. A person looking at a photograph can judge it in
        a moment; the guard exists for what happens with nobody watching.

        Never touches a key that already has an entry, so it can neither
        overwrite a photo nor re-run a search that already came back empty.
        """
        key = self.key_for(name, gtin)
        if key in self.entries or key in self._in_flight:
            return None
        # Nothing in the hardware aisle is in a food database. Skip the
        # request rather than lean on the guard to throw the answer away.
        if not gtin and department in DEPARTMENTS_NO_LOOKUP:
            return await self._async_record(key, "", SOURCE_NONE)
        self._in_flight.add(key)
        try:
            candidates = await self.async_candidates(name, gtin, limit=8)
            for candidate in candidates:
                # A barcode match is exact by definition - there is nothing to
                # second-guess, and the printed name often differs from what
                # the household called it when naming the product.
                if not gtin and not _matches(name, candidate.get("name", "")):
                    continue
                record = await self.async_set_from_url(
                    key, candidate["thumb_url"], label=candidate["label"])
                if record is not None:
                    return record
            return await self._async_record(key, "", SOURCE_NONE)
        finally:
            self._in_flight.discard(key)


# Words that carry no identity. Dropping them stops "2 pvc elbow" being
# graded on its "2" and keeps pack sizes out of the comparison.
_NOISE_WORDS = frozenset({
    "a", "an", "and", "the", "of", "for", "with", "in", "to", "s",
    "oz", "ct", "pk", "lb", "lbs", "g", "kg", "ml", "l", "pack", "count",
})


def _tokens(text: str) -> set[str]:
    """Comparable words: lower case, no punctuation, no plurals, no noise."""
    import re

    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    out = set()
    for word in words:
        if len(word) > 3 and word.endswith("s"):
            word = word[:-1]          # elbows -> elbow, apples -> apple
        if word and word not in _NOISE_WORDS:
            out.add(word)
    return out


def _matches(query: str, candidate_name: str) -> bool:
    """Is this candidate the thing that was asked for?

    EVERY significant word of the item must appear in the product name. Not a
    score, not a threshold - the failures that made this necessary all shared
    one word out of five and looked plausible on that alone.

    It accepts what it should: "raisin bran" against "Kellogg's Raisin Bran",
    "milk" against "2% milk", "honey" against "Clover Honey", "sourdough
    bread" against "Sourdough Bread". It rejects "chop saw" blades against
    "Saw palmetto" and a pvc elbow against "Elbows".

    It is one-directional on purpose: the product name may say far more than
    the item does ("Kellogg's Raisin Bran Crunch Cereal, 24 oz"), because a
    shopping list is written in the fewest words that will do.
    """
    wanted = _tokens(query)
    if not wanted:
        return False
    return wanted.issubset(_tokens(candidate_name))


def _label(product_name: Any, brands: Any) -> str:
    """A readable name for a candidate.

    `brands` comes back as a string from the product API and as a list from
    the search API, which is a trap worth handling once here.
    """
    name = str(product_name or "").strip()
    if isinstance(brands, list):
        brand = ", ".join(str(b).strip() for b in brands if str(b).strip())
    else:
        brand = str(brands or "").strip()
    if name and brand:
        return f"{name} ({brand})"
    return name or brand


def _shrink(data: bytes) -> bytes:
    """Cut a phone photo down to a thumbnail. Runs in an executor.

    A modern phone camera produces 3-5 MB per shot, and the panel renders the
    whole list at once - a dozen of those would make the tablet crawl. If
    Pillow is unavailable the original bytes are stored instead: a slow
    picture still beats no picture, and the upload is size-capped anyway.
    """
    try:
        import io

        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image)   # phones shoot sideways
            image = image.convert("RGB")
            image.thumbnail((UPLOAD_MAX_EDGE, UPLOAD_MAX_EDGE))
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=82, optimize=True)
            return buffer.getvalue()
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("could not shrink uploaded image, storing as-is: %s", err)
        # NOT sliced to the cap - a truncated JPEG is a corrupt file, and the
        # only caller has already refused anything over it.
        return data
