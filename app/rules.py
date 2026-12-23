"""Safety rules. Every path (REST, MCP, Genie) must go through these."""
import hashlib, json

DIETS = {"nonveg": {"veg", "egg", "nonveg"}, "eggetarian": {"veg", "egg"},
         "veg": {"veg"}, "jain": {"veg"}}
ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"}
ALIASES = {"peanuts": ["peanut"], "groundnut": ["peanut"], "nuts": ["peanut", "tree_nut"],
           "tree nuts": ["tree_nut"], "milk": ["dairy"], "lactose": ["dairy"],
           "wheat": ["gluten"], "eggs": ["egg"], "prawn": ["shellfish"], "soya": ["soy"]}
EXTRA_CONFIRM_ABOVE = 2000


def normalise_allergens(words):
    out = set()
    for word in words:
        w = word.strip().lower()
        found = ALIASES.get(w, [w])
        if not set(found) <= ALLERGENS:
            raise ValueError(f"Unknown allergen: {word}")  # never silently drop one
        out.update(found)
    return out


def violations(dish, restaurant, profile):
    """Return reason codes. An empty list means the dish may be ordered."""
    reasons = []
    if dish.get("veg_type") not in DIETS.get(profile["diet"], set()):
        reasons.append("DIET")
    if profile["diet"] == "jain" and dish.get("jain_friendly") is not True:
        reasons.append("NOT_JAIN")
    if dish.get("allergens") is None:
        reasons.append("ALLERGEN_UNKNOWN")
    elif set(dish["allergens"]) & normalise_allergens(profile["allergens"]):
        reasons.append("ALLERGEN")
    if restaurant.get("is_open") is not True:
        reasons.append("CLOSED")
    if restaurant.get("city") != profile["city"]:
        reasons.append("OTHER_CITY")
    return reasons


def cart_hash(user_id, address, items):
    """items: [(dish_id, qty, unit_price)]. Any change gives a new hash."""
    payload = json.dumps([user_id, address, sorted(items)])
    return hashlib.sha256(payload.encode()).hexdigest()


def needs_extra_confirmation(total):
    return total > EXTRA_CONFIRM_ABOVE
