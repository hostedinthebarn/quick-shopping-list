"""Constants for Quick Shopping List."""

from __future__ import annotations

from datetime import timedelta

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers import config_validation as cv

DOMAIN = "quick_shopping_list"
NAME = "Quick Shopping List"
VERSION = "0.8.0"   # quick_shopping_list_item_changed event on every item write
MANUFACTURER = "Hosted in the Barn"

PANEL_FILENAME = "panel/main.js"
PANEL_URL = "quick-shopping-list"
PANEL_API_PATH = "/quick_shopping_list_static"
PANEL_API_URL = f"{PANEL_API_PATH}/main.js?v={VERSION}"
PANEL_TITLE = NAME
PANEL_ICON = "mdi:cart-outline"
PANEL_NAME = "quick-shopping-list-panel"

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

STORAGE_KEY = f"{DOMAIN}.storage"
STORAGE_VERSION_MAJOR = 1
STORAGE_VERSION_MINOR = 3   # 2 -> 3: per-store walk orders alongside items

ITEM_STATUS_ACTIVE = "active"
ITEM_STATUS_PURCHASED = "purchased"
ITEM_STATUSES = (ITEM_STATUS_ACTIVE, ITEM_STATUS_PURCHASED)
# Snooze is NOT a status. A snoozed item is still active - still needed - and
# only hidden from the views for a while. Making it a third status would make
# every `status == "active"` check in the pantry (dedupe, mark purchased on
# restock) quietly stop seeing it, and the pantry would push a duplicate.
SNOOZE_HOURS_DEFAULT = 24
SNOOZE_HOURS_MAX = 24 * 14
# HEB restored 2026-09-06. It had been dropped at some point, which orphaned
# four live list items still carrying `HEB` (alongside `OldStore` and `MC`) - see
# migrate_item in storage.py. Those become valid again with this line.
# MIRRORED in pantry_inventory/const.py - keep the two in sync by hand.
STORE_OPTIONS = ("All", "DIY", "Lowes", "Costco", "Walmart", "HEB")
# What get_item_store() returns when an item names no store.
DEFAULT_STORE = "All"

# ---------------------------------------------------------------------------
# Departments
# ---------------------------------------------------------------------------
# A department is a PLACE IN THE STORE, not a food category. Where the two
# disagree, location wins.
#
# The case that settled it: peach preserves. "Condiments & Sauces" is the
# correct CATEGORY and would walk you to the ketchup - but the store shelves jam
# with the peanut butter beside the bread. Classifying it correctly sends you to
# the wrong end of the shop, which is the exact failure this feature exists to
# prevent. So some slugs read oddly as categories (`bread_spreads`) and that is
# deliberate.
#
# ONE shared vocabulary across every store; each store's walk order lists only
# the departments it actually has, so Costco never renders `lumber_building` and
# Lowes never renders `produce`. That keeps categorisation store-agnostic and
# ordering store-specific - the separation the June 2026 design note got right.
#
# The order here is NOT a walk order. Walk orders are per-store and arrive in
# phase C; this is just the canonical listing order for pickers.
DEPARTMENTS: tuple[tuple[str, str], ...] = (
    # grocery
    ("produce", "Produce"),
    ("bakery", "Bakery"),
    ("bread_spreads", "Bread & Spreads"),
    ("deli", "Deli"),
    ("meat_seafood", "Meat & Seafood"),
    ("dairy_eggs", "Dairy & Eggs"),
    ("breakfast_cereal", "Breakfast & Cereal"),
    ("coffee_tea", "Coffee & Tea"),
    ("canned_dry", "Canned & Dry Goods"),
    ("condiments_sauces", "Condiments & Sauces"),
    ("baking_spices", "Baking & Spices"),
    ("snacks", "Snacks"),
    ("beverages", "Beverages"),
    ("alcohol", "Alcohol"),
    ("frozen", "Frozen"),
    ("household_paper", "Household & Paper"),
    ("health_beauty", "Health & Beauty"),
    ("pet", "Pet"),
    # non-grocery
    ("tools_hardware", "Tools & Hardware"),
    ("lumber_building", "Lumber & Building Materials"),
    ("paint_sundries", "Paint & Sundries"),
    ("electrical", "Electrical"),
    ("plumbing", "Plumbing"),
    ("garden_outdoor", "Garden & Outdoor"),
    ("automotive", "Automotive"),
    ("office_stationery", "Office & Stationery"),
    ("clothing", "Clothing"),
    # fallback
    ("other", "Other"),
)
DEPARTMENT_SLUGS: tuple[str, ...] = tuple(slug for slug, _ in DEPARTMENTS)
DEPARTMENT_LABELS: dict[str, str] = {slug: label for slug, label in DEPARTMENTS}
DEPARTMENT_OTHER = "other"
# "" means NOT YET CLASSIFIED, which is a different thing from `other`. `other`
# is a decision - it belongs to no department here; "" is the absence of one.
# Collapsing them would make an unclassified backlog invisible.
DEPARTMENT_UNSET = ""

# Departments Open Food Facts is never asked about. It is a FOOD database, and
# asked anyway it answers confidently and wrongly: "framing and trim blades for
# chop saw" came back as saw palmetto, and "2\u2019\u2019 pvc elbow" as a bag of
# elbow pasta. Both were rejected by the match guard in images.py in the end,
# but not asking at all is cheaper and states the intent. The picker still
# searches on demand for these - a person can judge a picture; the guard is
# only there for what happens with nobody watching.
DEPARTMENTS_NO_LOOKUP: frozenset[str] = frozenset({
    "tools_hardware", "lumber_building", "paint_sundries", "electrical",
    "plumbing", "garden_outdoor", "automotive", "office_stationery",
    "clothing",
})

SERVICE_ADD_ITEM = "add_item"
SERVICE_UPDATE_ITEM = "update_item"
SERVICE_MARK_PURCHASED = "mark_purchased"
SERVICE_MARK_ACTIVE = "mark_active"
SERVICE_DELETE_ITEM = "delete_item"
SERVICE_CLEAR_PURCHASED = "clear_purchased"
SERVICE_LIST_ITEMS = "list_items"
SERVICE_SET_WALK_ORDER = "set_walk_order"
SERVICE_LIST_GROUPED = "list_grouped"
SERVICE_CLASSIFY_UNSORTED = "classify_unsorted"
SERVICE_REFRESH_IMAGES = "refresh_images"
SERVICE_START_CAPTURE_SESSION = "start_capture_session"
SERVICE_STOP_CAPTURE_SESSION = "stop_capture_session"
SERVICE_SNOOZE_ITEM = "snooze_item"
SERVICE_UNSNOOZE_ITEM = "unsnooze_item"

# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------
# Fired on the HA bus after every item write has been saved, so anything that
# reacts to the list (a notifier, a dashboard) listens for one event instead of diffing the sensor.
# The event says WHAT changed; deciding whether it matters - "is this a
# non-Walmart addition?" - belongs to the listener, not here.
EVENT_ITEM_CHANGED = f"{DOMAIN}_item_changed"
EVENT_ACTION_ADDED = "added"
EVENT_ACTION_UPDATED = "updated"
EVENT_ACTION_DELETED = "deleted"

DEFAULT_CAPTURE_SESSION_ID = "_global"
CAPTURE_SESSION_TIMEOUT = timedelta(minutes=10)

# ---------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------
# Items carry a thumbnail so the list can be read at a glance rather than
# parsed. Pictures live in their OWN store, keyed by the identity of the thing
# rather than by the list item, so buying the milk does not throw away the
# picture of milk. See images.py for why.
IMAGES_STORAGE_KEY = f"{DOMAIN}.images"
IMAGES_STORAGE_VERSION_MAJOR = 1
IMAGES_STORAGE_VERSION_MINOR = 1
# Under .storage, which is gitignored in /config and included in HA backups -
# so the photos are backed up with the rest of the instance and never end up
# in the config repo.
IMAGES_DIR_NAME = "quick_shopping_list_images"
IMAGES_STATIC_PATH = "/quick_shopping_list_images"
UPLOAD_URL = "/api/quick_shopping_list/image"
# Phone photos arrive at 3-5 MB; anything past this is a mistake, not a photo.
UPLOAD_MAX_BYTES = 12 * 1024 * 1024
UPLOAD_MAX_EDGE = 400          # px; the row renders it at 44

# Open Food Facts. No key, no account - it asks only for an identifying
# User-Agent, so give it a real one.
OFF_USER_AGENT = "HomeAssistant-quick-shopping-list/1.0 (+https://github.com/hostedinthebarn/quick-shopping-list)"
OFF_TIMEOUT = 15
OFF_MIN_INTERVAL = 1.2         # seconds between calls; the search endpoint is
                               # the rate-limited one and a backfill can be 150
                               # items long
OFF_PRODUCT_URL = "https://world.openfoodfacts.org/api/v2/product/{code}.json"
# The US filter is load-bearing, not a nicety: without it the popularity
# ranking answers "honey" with granola bars. See images.py.
OFF_SEARCH_URL = (
    "https://search.openfoodfacts.org/search?q={query}&page_size={size}"
    "&fields=code,product_name,brands,image_front_small_url"
)
OFF_MAX_BYTES = 2 * 1024 * 1024

CONFIG_STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Optional("admin_only", default=True): cv.boolean,
        vol.Optional("sidebar_title", default=PANEL_TITLE): cv.string,
    }
)


def get_options_schema(config_entry: ConfigEntry) -> vol.Schema:
    """Return the options flow schema."""
    return vol.Schema(
        {
            vol.Optional(
                "admin_only",
                default=config_entry.options.get(
                    "admin_only", config_entry.data.get("admin_only", True)
                ),
            ): cv.boolean,
            vol.Optional(
                "sidebar_title",
                default=config_entry.options.get(
                    "sidebar_title",
                    config_entry.data.get("sidebar_title", PANEL_TITLE),
                ),
            ): cv.string,
        }
    )

# ---------------------------------------------------------------------------
# Walk orders
# ---------------------------------------------------------------------------
# A walk order is the sequence of departments for ONE store. This is the only
# store-specific piece of the whole feature: classification is store-agnostic
# (jam is bread_spreads everywhere), ordering is not.
#
# Each store lists only the departments it actually HAS, so Costco never renders
# `lumber_building` and Lowes never renders `produce`. A department present on an
# item but missing from the store's order still renders - it sorts to the end,
# beside the unclassified - because silently hiding an item you need to buy is
# the one failure this feature must not have.
#
# EVERY ORDER BELOW IS A GUESS. None has been walked. They exist so the grouped
# view can ship without waiting on field data; correct them from real trips with
# the set_walk_order service. Least confident: `bread_spreads` at Walmart -
# packaged bread sits by the bakery in some Supercenters and in a centre aisle
# in others.
#
# DIY is deliberately a CATCH-ALL for interchangeable hardware stores
# (2026-09-04), so its order is a generic hardware-store shape and cannot be
# tuned to any one shop. The payoff there is grouping, not an accurate walk.
DEFAULT_WALK_ORDERS: dict[str, tuple[str, ...]] = {
    # CONFIRMED 2026-09-04 by walking one real store - this is no longer a guess.
    # Two placements look wrong from a generic Supercenter layout and were queried explicitly; both are right for this store, so do NOT "fix"
    # them back:
    #   frozen at 4  - right after the deli, not the usual back wall.
    #   dairy_eggs at 15 - a back-wall run past the beverage and alcohol aisles,
    #                      not part of the early fresh perimeter.
    # Together they mean two separate cold sections, front and back. The cost of
    # frozen at 4 is that it rides in the trolley all shop; ordering for the WALK
    # beat ordering for the COLD CHAIN, knowingly.
    # The shopper enters on the GROCERY side and walks the perimeter before the aisles.
    "Walmart": (
        "produce", "bakery", "deli", "frozen", "meat_seafood",
        "bread_spreads", "breakfast_cereal", "coffee_tea", "canned_dry",
        "condiments_sauces", "baking_spices", "snacks", "beverages", "alcohol",
        "dairy_eggs", "household_paper", "health_beauty", "pet", "clothing",
        "office_stationery", "automotive", "garden_outdoor", "other",
    ),
    "Costco": (
        "produce", "bakery", "meat_seafood", "deli", "dairy_eggs", "frozen",
        "snacks", "coffee_tea", "beverages", "alcohol", "canned_dry",
        "household_paper", "health_beauty", "pet", "clothing", "other",
    ),
    "Lowes": (
        "garden_outdoor", "lumber_building", "tools_hardware", "paint_sundries",
        "electrical", "plumbing", "other",
    ),
    # A GUESS, unwalked - every note in DEFAULT_WALK_ORDERS applies here twice
    # over. Shaped like a Texas HEB: enter into produce, work the perimeter
    # left through bakery and the meat counter, centre aisles, then the cold
    # run along the far wall. Correct it from a real trip with set_walk_order.
    "HEB": (
        "produce", "bakery", "bread_spreads", "deli", "meat_seafood",
        "canned_dry", "condiments_sauces", "baking_spices",
        "breakfast_cereal", "coffee_tea", "snacks", "beverages", "alcohol",
        "household_paper", "health_beauty", "pet", "frozen", "dairy_eggs",
        "other",
    ),
    "DIY": (
        "garden_outdoor", "lumber_building", "tools_hardware", "paint_sundries",
        "electrical", "plumbing", "automotive", "other",
    ),
}
# The fallback for a store with no order of its own, including "All" and any
# value that drifted in (OldStore, MC - HEB is a real store again as of
# 2026-09-06). Canonical vocabulary order.
DEFAULT_WALK_ORDER_FALLBACK: tuple[str, ...] = DEPARTMENT_SLUGS
