import contextlib, secrets, uuid
from typing import Literal
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from mcp.server.transport_security import TransportSecuritySettings
from starlette.concurrency import run_in_threadpool
from app.api import router
from app.web import router as web_router
from app.auth import hash_token, user_for_token
from app.mcp_server import mcp
from app.db import connect
from app.rules import normalise_allergens
from app.service import ServiceError

# Bearer tokens protect /mcp; the SDK's localhost-only host check would reject the Render domain
mcp_app = mcp.streamable_http_app(
    stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))


@contextlib.asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)


@app.middleware("http")
async def mcp_auth(request, call_next):
    if request.url.path.startswith("/mcp"):
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not await run_in_threadpool(user_for_token, token):
            return JSONResponse({"error": "invalid token"}, 401, {"WWW-Authenticate": "Bearer"})
    return await call_next(request)


class EvalProfile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: str
    budget: int = Field(gt=0)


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
app.router.routes.extend(mcp_app.routes)
app.include_router(web_router)


@app.get("/")
def home():
    return FileResponse("static/index.html")
