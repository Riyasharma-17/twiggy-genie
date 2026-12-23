import os
import pytest

if not os.getenv("DATABASE_URL"):
    pytest.skip("needs DATABASE_URL (use a test database)", allow_module_level=True)

from fastapi.testclient import TestClient
from app.auth import user_for_token
from app.main import app
from app.seed import seed

seed()
client = TestClient(app)
BODY = {"diet": "veg", "allergens": ["peanuts"], "city": "pune", "budget": 500}


def test_fresh_user_each_time():
    first = client.post("/api/eval/token", json=BODY).json()["token"]
    second = client.post("/api/eval/token", json=BODY).json()["token"]
    assert first != second
    user = user_for_token(first)
    assert (user["city"], user["allergens"]) == ("Pune", ["peanut"])
    assert user_for_token("wrong") is None


@pytest.mark.parametrize("change", [{"city": "Goa"}, {"diet": "vegan"}, {"allergens": ["sesame"]}])
def test_bad_profile_rejected(change):
    assert client.post("/api/eval/token", json={**BODY, **change}).status_code == 422
