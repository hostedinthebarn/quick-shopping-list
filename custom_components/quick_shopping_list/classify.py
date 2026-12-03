"""Guess a department from an item's name.

Pure functions, no Home Assistant imports, so they are directly testable.

This is a KEYWORD DICT, not a model. The June 2026 design proposed an Ollama
fallback for the long tail; that was dropped once `product_id` landed, because
anything scanned carries a department from its pantry Product and never reaches
this code. What is left is free text - and the free text on this list is a
bounded household vocabulary, plus DIY items that have no barcodes and so can
never be classified any other way.

Getting it wrong is cheap (one dropdown correction) but not free, so the rule
below is deliberately conservative: no match returns "", which renders under
Unsorted, and that is a better outcome than a confident wrong aisle.
"""

from __future__ import annotations

import re

# LONGEST MATCH WINS, not first match. This is the whole trick, and it is what
# makes overlapping vocabulary safe:
#   "peanut butter"  -> bread_spreads, not dairy_eggs ("butter")
#   "toilet paper"   -> household_paper, not office_stationery ("paper")
#   "sliced turkey"  -> deli, not meat_seafood ("turkey")
# Matching is on WORD BOUNDARIES, so "ham" does not match "hammer" and "oil"
# does not match "boiler".
DEPARTMENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "produce": (
        "apple", "apples", "banana", "bananas", "lettuce", "spinach", "salad",
        "tomato", "tomatoes", "onion", "onions", "potato", "potatoes",
        "carrot", "carrots", "celery", "cucumber", "avocado", "lemon", "lime",
        "orange", "oranges", "grapes", "berries", "strawberries", "blueberries",
        "broccoli", "garlic", "mushrooms", "bell pepper", "produce",
    ),
    "bakery": (
        "bagel", "bagels", "croissant", "donut", "donuts", "doughnut",
        "muffin", "muffins", "cake", "birthday cake", "pie crust",
    ),
    "bread_spreads": (
        "sourdough", "sourdough loaf", "brioche", "pita",
        "bread", "buns", "hamburger buns", "hot dog buns", "rolls",
        "jam", "jelly", "preserves", "marmalade", "peanut butter",
        "nutella", "hazelnut spread", "honey", "almond butter",
    ),
    "deli": (
        "deli", "rotisserie", "rotisserie chicken", "lunch meat", "lunchmeat",
        "sliced turkey", "sliced ham", "salami", "prosciutto",
    ),
    "meat_seafood": (
        "chicken", "chicken breast", "beef", "ground beef", "steak", "pork",
        "bacon", "sausage", "ribs", "salmon", "shrimp", "fish", "tilapia",
        "turkey", "ham", "mince",
    ),
    "dairy_eggs": (
        "colby jack", "colby", "mozzarella", "cheddar", "string cheese",
        "milk", "eggs", "egg", "butter", "cheese", "shredded cheese",
        "cream cheese", "sour cream", "yogurt", "yoghurt", "cream",
        "half and half", "cottage cheese",
    ),
    "breakfast_cereal": (
        "raisin bran", "cereals", "cheerios", "corn flakes",
        "cereal", "oatmeal", "oats", "granola", "pancake", "pancake mix",
        "waffle mix", "pop tarts", "syrup", "maple syrup", "grits",
    ),
    "coffee_tea": (
        "coffee", "tea", "k-cup", "k-cups", "kcup", "kcups", "coffee pods",
        "espresso", "creamer", "coffee filters",
    ),
    "canned_dry": (
        "rice", "pasta", "spaghetti", "noodles", "macaroni", "beans",
        "black beans", "soup", "broth", "stock", "tuna", "canned",
        "tomato sauce", "lentils", "ramen",
    ),
    "condiments_sauces": (
        "ketchup", "mustard", "mayo", "mayonnaise", "salsa", "hot sauce",
        "soy sauce", "bbq sauce", "barbecue sauce", "dressing", "ranch",
        "pickles", "vinegar", "olive oil", "relish",
    ),
    "baking_spices": (
        "flour", "sugar", "brown sugar", "baking soda", "baking powder",
        # NOT bare "vanilla": it is a FLAVOUR that turns up on shakes, yoghurt
        # and ice cream far more often than it names a baking ingredient, and it
        # was stealing "Premier protein vanilla" from beverages. The baking item
        # is the extract.
        "vanilla extract", "yeast", "cinnamon", "black pepper", "spice", "spices",
        "chocolate chips", "cocoa", "sprinkles", "food coloring",
    ),
    "snacks": (
        "ruffles", "ripples", "doritos", "cheez its",
        "chips", "crackers", "cookies", "candy", "gum", "popcorn",
        "pretzels", "nuts", "trail mix", "granola bars", "protein balls",
        "snack", "snacks", "jerky", "peanut butter crackers",
    ),
    "beverages": (
        "protein", "protein drink", "vanilla protein", "chocolate protein",
        "soda", "coke", "pepsi", "sprite", "juice", "orange juice",
        "bottled water", "sparkling water", "gatorade", "powerade",
        "energy drink", "protein shake", "lemonade", "soft drinks",
    ),
    "alcohol": (
        "beer", "wine", "vodka", "whiskey", "whisky", "bourbon", "tequila",
        "rum", "gin", "hard seltzer", "michelob", "corona", "modelo",
        "budweiser", "ipa", "champagne", "prosecco",
    ),
    "frozen": (
        "frozen", "ice cream", "frozen pizza", "popsicles", "frozen veg",
        "frozen vegetables", "ice", "frozen waffles",
    ),
    "household_paper": (
        "paper plates", "tide", "clorox", "wipes", "toilet brush",
        "paper cups", "plastic cutlery", "dryer sheets", "mop",
        "toilet paper", "paper towels", "paper towel", "napkins", "trash bags",
        "garbage bags", "detergent", "laundry detergent", "dish soap",
        "dishwasher pods", "bleach", "foil", "aluminum foil", "cling film",
        "ziploc", "sandwich bags", "sponges", "cleaner", "disinfectant",
        "fabric softener", "tissues",
    ),
    "health_beauty": (
        "moisturizer", "moisturiser", "bodywash", "body soap",
        "face wash", "antihistamine", "allergy", "dental picks",
        "feminine", "bar soap", "magnesium", "boron", "supplement",
        "supplements", "melatonin", "collagen",
        "shampoo", "conditioner", "toothpaste", "toothbrush", "deodorant",
        "body wash", "hand soap", "razors", "shaving cream", "lotion",
        "sunscreen", "vitamins", "ibuprofen", "tylenol", "advil", "razor blades",
        "band aids", "bandaids", "floss",
    ),
    "pet": (
        "dog chews", "chews", "dog bones",
        "dog food", "cat food", "dog treats", "cat treats", "cat litter",
        "litter", "dentastix", "pet food", "flea", "puppy pads",
    ),
    "tools_hardware": (
        "drill", "drill bit", "drill bits", "saw", "saw blade", "blade",
        "blades", "screws", "nails", "bolts", "nuts and bolts", "washers",
        "wrench", "hammer", "pliers", "screwdriver", "tape measure",
        "sandpaper", "glue", "epoxy", "anchors", "hinges", "brackets",
        "utility knife", "duct tape", "zip ties",
    ),
    "lumber_building": (
        "lumber", "plywood", "2x4", "2x6", "4x4", "drywall", "studs",
        "boards", "osb", "concrete", "cement", "mortar", "rebar",
        "insulation", "shingles", "siding", "fence posts", "trim board",
    ),
    "paint_sundries": (
        "paint", "primer", "paint brush", "paint brushes", "roller",
        "rollers", "caulk", "wood stain", "painters tape", "spackle",
        "drop cloth", "putty",
    ),
    "electrical": (
        "wire", "romex", "outlet", "outlets", "breaker", "conduit",
        "light switch", "extension cord", "light bulb", "light bulbs",
        "bulbs", "junction box", "wire nuts",
    ),
    "plumbing": (
        "pvc", "pipe", "pipes", "fittings", "faucet", "shut off valve",
        "valve", "coupling", "teflon tape", "p-trap", "supply line",
        "toilet flapper", "drain",
    ),
    "garden_outdoor": (
        "mulch", "potting soil", "topsoil", "fertilizer", "grass seed",
        "weed killer", "garden hose", "sprinkler", "plants", "seeds",
        "pots", "wheelbarrow",
    ),
    "automotive": (
        "motor oil", "oil filter", "air filter", "wiper blades", "wipers",
        "washer fluid", "antifreeze", "coolant", "car wash", "brake fluid",
    ),
    "clothing": (
        "socks", "t-shirt", "t-shirts", "tshirt", "shirt", "shorts",
        "underwear", "pants", "jeans", "jacket", "pyjamas", "pajamas",
        "sweatshirt", "hoodie", "bra", "leggings", "swimsuit", "boots",
        "shoes", "sandals", "hat", "belt",
    ),
    "office_stationery": (
        "printer paper", "copy paper", "ink", "printer ink", "toner",
        "envelopes", "stamps", "pens", "pencils", "notebook", "notepad",
        "folders", "labels", "binder",
    ),
}


# Lumber and hardware are written as dimensions, not words: "2x6x10'" is one
# token, so a `2x6` keyword can never match it - there is no word boundary
# before the x10. A pattern catches the whole family instead of chasing sizes.
# Weighted like a long keyword so it beats an incidental word match.
_PATTERNS: tuple[tuple[str, str, int], ...] = (
    (r"\b\d+\s?x\s?\d+(\s?x\s?\d+)?['\"]?\b", "lumber_building", 12),
    # Romex gauges ONLY, spelled out. A general \d+/\d+ was tried and is a bug:
    # it matches every imperial fraction, so `2 1/2" U bolts` classified as
    # electrical. Caught by a dry run over real history, not by review.
    (r"\b(?:14|12|10|8|6)/(?:2|3)\b", "electrical", 10),
)


def _matches(text: str, keyword: str) -> bool:
    """Word-boundary match, so 'ham' does not fire on 'hammer'.

    Also matches the simple plural, because the list is written in whichever
    number came to mind: 'cake' is a keyword and 'Unicorn Cakes' was missing it,
    which is a whole class of miss rather than one item.
    """
    if re.search(rf"\b{re.escape(keyword)}\b", text) is not None:
        return True
    if not keyword.endswith("s"):
        return re.search(rf"\b{re.escape(keyword)}s\b", text) is not None
    return False


def classify(name: str) -> str:
    """Return a department slug for this item name, or "" if unsure.

    "" is a real answer, not a failure: the item renders under Unsorted where
    it is visible and one tap from being corrected. A confident wrong aisle is
    worse, because it sends you to the wrong end of the shop and looks right.
    """
    text = (name or "").strip().lower()
    if not text:
        return ""
    best_slug, best_len = "", 0
    for slug, keywords in DEPARTMENT_KEYWORDS.items():
        for keyword in keywords:
            # Longest keyword wins - "peanut butter" must beat "butter".
            if len(keyword) > best_len and _matches(text, keyword):
                best_slug, best_len = slug, len(keyword)
    for pattern, slug, weight in _PATTERNS:
        if weight > best_len and re.search(pattern, text):
            best_slug, best_len = slug, weight
    return best_slug
