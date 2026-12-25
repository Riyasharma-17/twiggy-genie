import hashlib, json, secrets, uuid
from typing import Literal
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app import genie
from app.api import User
from app.auth import hash_token
from app.db import connect
from app.rules import normalise_allergens

router = APIRouter(prefix="/api")


class Login(BaseModel):
    email: str = Field(pattern=r".+@.+\..+")
    password: str = Field(min_length=8, max_length=100)


class Profile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
    address: str = Field(min_length=3, max_length=200)
    budget: int = Field(gt=0)


class Signup(Login, Profile):
    pass


def scrypt(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


def profile_values(db, p):
    try:
        allergens = sorted(normalise_allergens(p.allergens))
    except ValueError as e:
        raise HTTPException(422, str(e))
    at = db.execute("SELECT avg(lat) AS lat, avg(lng) AS lng FROM restaurants WHERE city=%s", [p.city]).fetchone()
    return [p.diet, allergens, p.city, p.address, at["lat"], at["lng"], p.budget]


@router.post("/signup")
def signup(body: Signup):
    salt, token, email = secrets.token_hex(16), secrets.token_urlsafe(32), body.email.lower()
    with connect() as db:
        values = profile_values(db, body)
        row = db.execute("INSERT INTO users (id,email,password_hash,token_hash,diet,allergens,city,address,lat,lng,budget) "
                         "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (email) DO NOTHING RETURNING id",
                         [uuid.uuid4(), email, f"{salt}:{scrypt(body.password, salt)}", hash_token(token), *values]).fetchone()
    if not row:
        raise HTTPException(409, "Email already registered")
    return {"token": token}


@router.post("/login")
def login(body: Login):
    token = secrets.token_urlsafe(32)
    with connect() as db:
        user = db.execute("SELECT id, password_hash FROM users WHERE email=%s", [body.email.lower()]).fetchone()
        salt, stored = user["password_hash"].split(":") if user else ("00" * 16, "")
        if not secrets.compare_digest(scrypt(body.password, salt), stored):
            raise HTTPException(401, "Wrong email or password")
        db.execute("UPDATE users SET token_hash=%s WHERE id=%s", [hash_token(token), user["id"]])
    return {"token": token}


@router.get("/profile")
def get_profile(user=User):
    return {k: user[k] for k in ("email", "diet", "allergens", "city", "address", "budget")}


@router.put("/profile")
def put_profile(body: Profile, user=User):
    with connect() as db:
        db.execute("UPDATE users SET diet=%s,allergens=%s,city=%s,address=%s,lat=%s,lng=%s,budget=%s WHERE id=%s",
                   [*profile_values(db, body), user["id"]])
        db.execute("DELETE FROM cart_items WHERE user_id=%s", [user["id"]])
        db.execute("DELETE FROM chats WHERE user_id=%s", [user["id"]])
    return get_profile({**user, **body.model_dump()})


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=500)


@router.post("/chat")
def chat(body: Message, user=User, authorization: str = Header("")):
    token = authorization.partition(" ")[2]

    async def lines():
        try:
            async for event in genie.chat(user, token, body.text):
                yield json.dumps(event) + "\n"
        except Exception as e:
            print("chat failed:", repr(e))
            yield json.dumps({"type": "reply", "text": "Something went wrong. Please try again."}) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")
