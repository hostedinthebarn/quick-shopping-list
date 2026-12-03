"""Parsing helpers for Quick Shopping List Assist phrases."""

from __future__ import annotations

from dataclasses import dataclass
import re

START_CAPTURE_COMMANDS = {
    "start adding items to my shopping list",
    "start adding to my shopping list",
    "start my shopping list",
    "start my grocery list",
}

START_CAPTURE_PATTERNS = (
    re.compile(
        r"^start adding items to (?:my\s+)?(?P<tag>.+?)\s+(?:shopping\s+list|grocery\s+list|list)$",
        re.I,
    ),
    re.compile(
        r"^start adding to (?:my\s+)?(?P<tag>.+?)\s+(?:shopping\s+list|grocery\s+list|list)$",
        re.I,
    ),
    re.compile(
        r"^start (?:my\s+)?(?P<tag>.+?)\s+(?:shopping\s+list|grocery\s+list|list)$",
        re.I,
    ),
)

STOP_CAPTURE_COMMANDS = {
    "done",
    "stop",
    "cancel",
    "finished",
    "thats all",
    "that's all",
}

SINGLE_SHOT_PATTERNS = (
    re.compile(r"^(?:add|put)\s+(.+?)\s+(?:to|on)\s+(?:my\s+)?shopping\s+list$", re.I),
    re.compile(r"^(?:add|put)\s+(.+?)\s+(?:to|on)\s+(?:my\s+)?grocery\s+list$", re.I),
    re.compile(
        r"^(?:add|put)\s+(.+?)\s+(?:to|on)\s+(?:my\s+)?(?P<tag>.+?)\s+(?:shopping\s+list|grocery\s+list|list)$",
        re.I,
    ),
)

NUMBER_WORDS = {
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
}

UNIT_WORDS = {
    "bag",
    "bags",
    "bottle",
    "bottles",
    "box",
    "boxes",
    "bunch",
    "bunches",
    "can",
    "cans",
    "carton",
    "cartons",
    "dozen",
    "gallon",
    "gallons",
    "jar",
    "jars",
    "lb",
    "lbs",
    "loaf",
    "loaves",
    "pack",
    "packs",
}

NUMERIC_QUANTITY_RE = re.compile(r"^\d+(?:[./]\d+)?$")


@dataclass(slots=True, frozen=True)
class ParsedShoppingItem:
    """Normalized shopping item from Assist."""

    raw_item: str
    item_name: str
    quantity: str = ""


@dataclass(slots=True, frozen=True)
class ParsedListReference:
    """Normalized virtual list target."""

    raw_name: str
    tag_name: str


def normalize_text(text: str) -> str:
    """Normalize text for intent matching."""
    return " ".join(text.strip().lower().replace(".", "").split())


def is_start_capture_command(text: str) -> bool:
    """Return whether the text starts capture mode."""
    return normalize_text(text) in START_CAPTURE_COMMANDS or extract_start_capture_tag(text) is not None


def normalize_tag_name(raw_tag: str) -> str:
    """Normalize a user-facing list tag name."""
    cleaned = " ".join(raw_tag.strip().split())
    if not cleaned:
        return ""
    return " ".join(word.capitalize() for word in cleaned.split(" "))


def extract_start_capture_tag(text: str) -> str | None:
    """Extract the target tag from a capture-start command."""
    normalized = normalize_text(text)
    if normalized in START_CAPTURE_COMMANDS:
        return None
    raw_text = " ".join(text.strip().split())
    for pattern in START_CAPTURE_PATTERNS:
        match = pattern.match(raw_text)
        if match is None:
            continue
        return normalize_tag_name(match.group("tag"))
    return None


def is_stop_capture_command(text: str) -> bool:
    """Return whether the text stops capture mode."""
    return normalize_text(text) in STOP_CAPTURE_COMMANDS


def extract_single_shot_item(text: str) -> tuple[str, str | None] | None:
    """Extract the shopping item and optional target tag from a single-shot utterance."""
    normalized = " ".join(text.strip().split())
    for pattern in SINGLE_SHOT_PATTERNS:
        match = pattern.match(normalized)
        if match is not None:
            raw_item = match.group(1).strip()
            raw_tag = match.groupdict().get("tag")
            return raw_item, (normalize_tag_name(raw_tag) if raw_tag else None)
    return None


def parse_shopping_item(text: str) -> ParsedShoppingItem:
    """Parse quantity and item name from free-form shopping text."""
    raw_item = " ".join(text.strip().split())
    if not raw_item:
        return ParsedShoppingItem(raw_item="", item_name="", quantity="")

    words = raw_item.split()
    first = words[0].lower()
    second = words[1].lower() if len(words) > 1 else ""

    quantity = ""
    quantity_word_count = 0

    if len(words) >= 2 and first in {"a", "an"}:
        quantity = "1"
        quantity_word_count = 1
    elif len(words) >= 2 and first in NUMBER_WORDS:
        quantity = f"{words[0]} {words[1]}" if second in UNIT_WORDS else words[0]
        quantity_word_count = 2 if second in UNIT_WORDS else 1
    elif len(words) >= 2 and NUMERIC_QUANTITY_RE.match(first):
        quantity = f"{words[0]} {words[1]}" if second in UNIT_WORDS else words[0]
        quantity_word_count = 2 if second in UNIT_WORDS else 1

    if quantity:
        item_name = " ".join(words[quantity_word_count:]).strip()
    else:
        item_name = raw_item

    if quantity == "1" and first in {"a", "an"}:
        item_name = " ".join(words[1:]).strip()

    return ParsedShoppingItem(
        raw_item=raw_item,
        item_name=item_name,
        quantity=quantity.strip(),
    )
