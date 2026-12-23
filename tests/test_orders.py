import os
import pytest

if not os.getenv("DATABASE_URL"):
    pytest.skip("needs DATABASE_URL (use a test database)", allow_module_level=True)

from fastapi.testclient import TestClient
from app.main import app
from app.seed import seed

seed()
client = TestClient(app)


def login(allergens=()):
    body = {"diet": "nonveg", "allergens": list(allergens), "city": "Pune", "budget": 500}
    token = client.post("/api/eval/token", json=body).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def filled_cart(h):
    dish = client.get("/api/restaurants", headers=h).json()[0]["dishes"][0]["dish_id"]
    assert client.post("/api/cart", json={"dish_id": dish}, headers=h).status_code == 200
    return dish


def place(h, cid):
    return client.post("/api/orders", json={"confirmation_id": cid}, headers=h)


def preview(h):
    return client.post("/api/orders/preview", headers=h).json()["confirmation_id"]


def test_confirmation_is_single_use_and_private():
    h = login()
    filled_cart(h)
    cid = preview(h)
    assert place(login(), cid).status_code == 409
    order = place(h, cid)
    assert order.status_code == 200
    assert place(h, cid).status_code == 409
    url = f"/api/orders/{order.json()['order_id']}"
    assert client.get(url, headers=login()).status_code == 404
    assert client.post(url + "/cancel", headers=h).json()["status"] == "CANCELLED"


def test_cart_change_voids_confirmation():
    h = login()
    dish = filled_cart(h)
    cid = preview(h)
    client.post("/api/cart", json={"dish_id": dish}, headers=h)
    assert place(h, cid).json()["code"] == "CART_CHANGED"


def test_allergen_dish_cannot_be_added():
    h = login(["dairy"])
    shown = client.get("/api/restaurants", headers=h).json()[0]["restaurant_id"]
    bad = next(d for d in client.get(f"/api/restaurants/{shown}/menu", headers=h).json() if "ALLERGEN" in d["blocked"])
    assert client.post("/api/cart", json={"dish_id": bad["dish_id"]}, headers=h).status_code == 409


def test_no_token():
    assert client.get("/api/cart").status_code == 401
