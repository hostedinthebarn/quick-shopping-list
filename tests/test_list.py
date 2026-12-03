"""Fast suite: plain Python, Home Assistant stubbed, every item made up.

    python3 -I tests/test_list.py

It pins what the list does today. Stubs are minimal on purpose: the point is
our logic, not Home Assistant's. `integration/` runs the real thing.
"""

import asyncio
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "quick_shopping_list"
NOW = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)


def _mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


class Clock:
    now = NOW


class Store:
    def __init__(self, *a, **k): self.data = None
    async def async_load(self): return self.data
    async def async_save(self, data): self.data = data


_mod("voluptuous", Schema=lambda s, **k: s, Optional=lambda k, **kw: k)
_mod("homeassistant")
_mod("homeassistant.config_entries", ConfigEntry=object)
_mod("homeassistant.core", HomeAssistant=object)
_cv = _mod("homeassistant.helpers.config_validation", boolean=bool, string=str,
           config_entry_only_config_schema=lambda domain: None)
_storage = _mod("homeassistant.helpers.storage", Store=Store)
_er = _mod("homeassistant.helpers.entity_registry", async_get=lambda hass: None)
_mod("homeassistant.helpers", config_validation=_cv, storage=_storage, entity_registry=_er)
_mod("homeassistant.helpers.event", async_call_later=lambda *a: (lambda: None),
     async_track_point_in_time=lambda *a: (lambda: None))
_dt = _mod("homeassistant.util.dt", now=lambda: Clock.now, parse_datetime=datetime.fromisoformat)
_mod("homeassistant.util", dt=_dt)
# The package's own __init__ needs all of Home Assistant; load its modules without it.
_mod("qsl", __path__=[str(PKG)])

from qsl import const  # noqa: E402
from qsl.classify import classify  # noqa: E402
from qsl.coordinator import QuickShoppingListManager, rollup_key  # noqa: E402
from qsl.models import ShoppingListItemRecord  # noqa: E402
from qsl.parsing import (  # noqa: E402
    extract_single_shot_item, extract_start_capture_tag, is_stop_capture_command,
    parse_shopping_item)
from qsl.storage import ShoppingListStore, migrate_item  # noqa: E402

OK = FAIL = 0


def chk(label, got, want):
    global OK, FAIL
    if got == want:
        OK += 1
    else:
        FAIL += 1
        print(f"  FAIL {label}\n       got  {got!r}\n       want {want!r}")


class Hass:
    def __init__(self):
        self.events = []
        self.bus = types.SimpleNamespace(
            async_fire=lambda name, data: self.events.append((name, data)))


def new_manager():
    Clock.now = NOW
    return QuickShoppingListManager(ShoppingListStore(Hass()))


async def raises(coro):
    try:
        await coro
    except ValueError:
        return True
    return False


def test_parsing():
    for text, want in (("two bags rice", ("two bags", "rice")), ("3 lemons", ("3", "lemons")),
                       ("an onion", ("1", "onion")), ("olive oil", ("", "olive oil")),
                       ("", ("", ""))):
        got = parse_shopping_item(text)
        chk(f"parse {text!r}", (got.quantity, got.item_name), want)
    chk("single shot", extract_single_shot_item("add milk to my shopping list"), ("milk", None))
    chk("single shot with a store", extract_single_shot_item("add screws to my diy list"),
        ("screws", "Diy"))
    chk("not a list command", extract_single_shot_item("turn on the lights"), None)
    chk("capture target", extract_start_capture_tag("start my costco list"), "Costco")
    chk("stop word", is_stop_capture_command("That's all."), True)


def test_classify():
    for name, want in (("peanut butter", "bread_spreads"), ("butter", "dairy_eggs"),
                       ("toilet paper", "household_paper"), ("hammer", "tools_hardware"),
                       ("2x6x10'", "lumber_building"), ("14/2 romex", "electrical"),
                       ("Unicorn Cakes", "bakery"), ("mystery widget", ""), ("", "")):
        chk(f"classify {name!r}", classify(name), want)


def test_models_and_vocabulary():
    rec = ShoppingListItemRecord.from_dict({"item_id": "a", "name": "Milk", "from_the_future": 1})
    chk("unknown keys dropped, defaults filled", (rec.name, rec.status, rec.tags), ("Milk", "active", []))
    chk("migrate lifts the store, keeps the tag",
        migrate_item({"item_id": "a", "tags": ["OldStore"]}),
        {"item_id": "a", "tags": ["OldStore"], "store": "OldStore"})
    chk("rollup ignores case and possessives", rollup_key("Rex’s Dog-food"), rollup_key("rex dog food"))
    for store, order in const.DEFAULT_WALK_ORDERS.items():
        chk(f"{store} is a store option", store in const.STORE_OPTIONS, True)
        chk(f"{store} order uses known departments", set(order) - set(const.DEPARTMENT_SLUGS), set())
    pickers = [line.split("[", 1)[1].rstrip("]\n").split(", ")
               for line in (PKG / "services.yaml").open(encoding="utf8")
               if "options: [All," in line]
    chk("service pickers found", len(pickers) > 0, True)
    for options in pickers:
        chk("service picker matches STORE_OPTIONS", tuple(options), const.STORE_OPTIONS)


async def test_items():
    m = new_manager()
    item = await m.async_add_item(name=" Milk ", store="Costco")
    chk("name trimmed, department guessed, store mirrored to the tag",
        (item.name, item.department, item.store, item.tags), ("Milk", "dairy_eggs", "Costco", ["Costco"]))
    chk("bad department refused", await raises(m.async_add_item(name="x", department="nope")), True)
    moved = await m.async_update_item(item.item_id, store="Walmart")
    chk("moving store drops the old tag", (moved.store, moved.tags), ("Walmart", ["Walmart"]))
    chk("the event carries the previous store",
        m.store.hass.events[-1][1]["previous_store"], "Costco")
    bought = await m.async_update_item(item.item_id, status="purchased")
    chk("purchase is stamped", bought.purchased_at, NOW.isoformat())
    chk("unknown status refused", await raises(m.async_update_item(item.item_id, status="lost")), True)
    await m.async_add_item(name="Eggs")
    chk("clear removes only purchased", await m.async_clear_purchased(), 1)
    chk("the active item stays", [i.name for i in m.list_items()], ["Eggs"])
    chk("actions announced", [e[1]["action"] for e in m.store.hass.events],
        ["added", "updated", "updated", "added", "deleted"])


async def test_grouping():
    m = new_manager()
    for name, store in (("milk", "Walmart"), ("bananas", "Walmart"),
                        ("mystery widget", "Walmart"), ("plywood", "Walmart"), ("screws", "DIY")):
        await m.async_add_item(name=name, store=store)

    def groups(store="Walmart"):
        return [(g["department"], [i["name"] for i in g["items"]])
                for g in m.group_active_items(store)]

    chk("walk order, with the rest visible as Unsorted", groups(),
        [("produce", ["bananas"]), ("dairy_eggs", ["milk"]), ("", ["mystery widget", "plywood"])])
    await m.async_set_walk_order("Walmart", ["dairy_eggs", "produce", "produce"])
    chk("an override reorders", [g[0] for g in groups()], ["dairy_eggs", "produce", ""])
    chk("unknown department refused", await raises(m.async_set_walk_order("Walmart", ["nope"])), True)
    await m.async_set_walk_order("Walmart", [])
    chk("an empty order restores the default", m.get_walk_order("Walmart"),
        list(const.DEFAULT_WALK_ORDERS["Walmart"]))
    chk("All shows every store", sum(len(names) for _, names in groups("All")), 5)


async def test_snooze():
    m = new_manager()
    item = await m.async_add_item(name="milk")
    await m.async_snooze_item(item.item_id, hours=2)
    chk("snoozed item is hidden", m.group_active_items("All"), [])
    chk("but still active", m.get_item(item.item_id).status, "active")
    Clock.now = NOW + timedelta(hours=2, seconds=1)
    chk("and back when the time passes", len(m.group_active_items("All")), 1)
    chk("zero hours refused", await raises(m.async_snooze_item(item.item_id, hours=0)), True)


async def test_rollup_and_storage():
    m = new_manager()
    for day, name in enumerate(("Alex moisturizer", "Alex’s moisturizer")):
        Clock.now = NOW + timedelta(days=day)
        item = await m.async_add_item(name=name)
        await m.async_update_item(item.item_id, status="purchased")
    rollup = m.purchased_rollup()
    chk("two spellings, one line, newest name",
        [(g["name"], g["count"]) for g in rollup], [("Alex’s moisturizer", 2)])
    again = ShoppingListStore(m.store.hass)
    again._store.data = m.store._store.data
    await again.async_load()
    chk("storage round trip", again.items, m.store.items)


async def main():
    test_parsing()
    test_classify()
    test_models_and_vocabulary()
    for test in (test_items, test_grouping, test_snooze, test_rollup_and_storage):
        await test()
    print(f"\n{OK} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
