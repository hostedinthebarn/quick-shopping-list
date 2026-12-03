# Quick Shopping List

A shopping list for Home Assistant that sorts itself into the order you walk the shop.

- **Departments:** items are sorted by where they sit in the store, guessed from the name. Anything it can't place shows under Unsorted.
- **Walk order per store:** change it with the `set_walk_order` action.
- **Voice:** an Assist conversation agent takes "add milk to my shopping list", or a run of items one after another.
- **Snooze** an item until you need it.
- **Pictures:** take your own, or let it look one up.
- **Automations:** every change fires a `quick_shopping_list_item_changed` event.

It works alone, or with [Pantry Inventory](https://github.com/hostedinthebarn/pantry-inventory), which adds items as they run low.

**Where this is going:** the plan is for this list to become part of Pantry Inventory, as its built-in shopping list. When that ships, this repo will be archived and point there.

## Install

In HACS, add `https://github.com/hostedinthebarn/quick-shopping-list` as a custom repository (type: Integration), install it and restart Home Assistant. Then go to Settings > Devices & services > Add integration > Quick Shopping List.

## Privacy

When an item has no picture, its barcode or name is sent to [Open Food Facts](https://world.openfoodfacts.org) to find one. Hardware, clothing and similar departments are never looked up automatically. Nothing else leaves your Home Assistant.

## Known limits

- The store names (Walmart, Costco, HEB, Lowes, DIY) are fixed in `const.py`. They aren't a setting yet.
- The walk orders are starting guesses, except Walmart's, which matches one real store.
- It isn't a Home Assistant to-do list.

## Tests

- `python3 -I tests/test_list.py`: fast, plain Python, no installs.
- `uv sync --python 3.14 --locked && .venv/bin/python -m pytest`: real Home Assistant core.

## Licence

MIT. The bundled Lit library is BSD-3-Clause; see `custom_components/quick_shopping_list/panel/dist/vendor/THIRD_PARTY_NOTICES.md`.
