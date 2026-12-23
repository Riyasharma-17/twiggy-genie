import hashlib, secrets, uuid
from typing import Literal
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from app.api import router
from app.db import connect
from app.rules import normalise_allergens
from app.service import ServiceError

app = FastAPI(title="Twiggy Commerce API")


class EvalProfile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: str
    budget: int = Field(gt=0)


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()  # raw token is never stored


def user_for_token(token):
    with connect() as db:
        return db.execute("SELECT * FROM users WHERE token_hash = %s",
                          [hash_token(token)]).fetchone()


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/eval/token")
def eval_token(profile: EvalProfile):
    try:
        allergens = sorted(normalise_allergens(profile.allergens))
    except ValueError as e:
        raise HTTPException(422, str(e))
    with connect() as db:
        # A new user starts at the centre of the city's restaurants
        place = db.execute(
            "SELECT city, avg(lat) AS lat, avg(lng) AS lng FROM restaurants "
            "WHERE lower(city) = lower(%s) GROUP BY city", [profile.city.strip()]).fetchone()
        if not place:
            raise HTTPException(422, f"Unsupported city: {profile.city}")
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO users (id, token_hash, diet, allergens, city, lat, lng, budget) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            [uuid.uuid4(), hash_token(token), profile.diet, allergens,
             place["city"], place["lat"], place["lng"], profile.budget])
    return {"token": token}


@app.exception_handler(ServiceError)
def service_error(request, e):
    status = 404 if e.code == "NOT_FOUND" else 409
    return JSONResponse({"code": e.code, "message": e.message}, status)


app.include_router(router)
