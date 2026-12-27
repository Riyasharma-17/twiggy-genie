import json, os, pytest
from app.rules import violations, normalise_allergens, cart_hash, needs_extra_confirmation

R = {"is_open": True, "city": "Pune"}

def dish(veg="veg", jain=False, allergens=()):
    return {"veg_type": veg, "jain_friendly": jain, "allergens": list(allergens)}

def user(diet="nonveg", allergens=()):
    return {"diet": diet, "allergens": list(allergens), "city": "Pune"}

@pytest.mark.parametrize("d,u,code", [
    (dish("egg"), user("veg"), "DIET"),
    (dish("nonveg"), user("eggetarian"), "DIET"),
    (dish(), user("jain"), "NOT_JAIN"),
    (dish(allergens=["tree_nut"]), user(allergens=["nuts"]), "ALLERGEN"),
    ({**dish(), "allergens": None}, user(), "ALLERGEN_UNKNOWN"),
])
def test_blocked(d, u, code):
    assert code in violations(d, R, u)

def test_closed_and_allowed():
    assert violations(dish(), {**R, "is_open": False}, user()) == ["CLOSED"]
    assert violations(dish("egg"), R, user("eggetarian")) == []

def test_unknown_allergen_rejected():
    with pytest.raises(ValueError):
        normalise_allergens(["sesame"])

def test_cart_change_changes_hash():
    assert cart_hash("u", "a", [("D1", 1, 100)]) != cart_hash("u", "a", [("D1", 2, 100)])

def test_threshold_is_strictly_above():
    assert not needs_extra_confirmation(2000) and needs_extra_confirmation(2001)


def test_search_words():
    from app.service import matches
    assert matches("paneer biryanis", "Masala Cafe Paneer Dum Biryani")
    assert matches("jain lunch", "Dosa Darbar Idli Sambar")
    assert matches("dessert", "Sweet Corner Gulab Jamun") and not matches("dessert", "Sweet Corner Masala Dosa")
